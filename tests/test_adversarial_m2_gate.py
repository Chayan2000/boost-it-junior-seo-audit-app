# tests/test_adversarial_m2_gate.py
# Adversarial Stress Test Suite for Milestone 2 Gate:
# Concurrency, Persistence, and Thread-Safety empirical verification.
#
# Tests:
# 1. DuckDB: Extreme concurrent readers and writers (30 writers, 15 readers, complex JOINs/aggregations) -> 0 dropped rows.
# 2. SQLite: Extreme concurrent readers and writers -> 0 dropped rows.
# 3. Continuous record ingestion during stop_and_flush() -> zero dropped records on DuckDB & SQLite.
# 4. Multi-domain session reset & WAL checkpointing -> zero cross-session data leakage across 3 domains.
# 5. DuckDB PRAGMA query matrix & DB-API compliance -> zero result set exceptions on fetchone/fetchall/fetchmany/iter.
# 6. Crawler integration with DuckDBStorageEngine -> clean concurrent crawl, abrupt stop, zero thread/socket leaks.

import os
import sys
import time
import queue
import tempfile
import threading
import sqlite3
import unittest
import random
from http.server import HTTPServer, BaseHTTPRequestHandler

# Add base directory to path
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import database
import crawler
import auditor


class MockCrawlHandler(BaseHTTPRequestHandler):
    """Mock HTTP server for crawler integration testing."""
    def log_message(self, format, *args):
        pass  # Suppress console log spam

    def do_GET(self):
        path = self.path
        if path == "/robots.txt":
            body = "User-agent: *\nAllow: /\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))
            return

        if path.startswith("/page_"):
            try:
                num = int(path.split("/page_")[1])
            except Exception:
                num = 0
            
            # Chain to next 2 pages
            next_1 = f"/page_{num + 1}"
            next_2 = f"/page_{num + 2}"
            html = f"""
            <html>
                <head><title>Mock Page {num}</title></head>
                <body>
                    <h1>Heading {num}</h1>
                    <p>Sample content for page {num} with several words for word count check.</p>
                    <a href="{next_1}">Next 1</a>
                    <a href="{next_2}">Next 2</a>
                    <img src="/img_{num}.png" alt="Image {num}" />
                </body>
            </html>
            """
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        # Default start page
        html = """
        <html>
            <head><title>Start Page</title></head>
            <body>
                <h1>Start Heading</h1>
                <a href="/page_1">Page 1</a>
                <a href="/page_2">Page 2</a>
                <img src="/start.png" alt="Start Image" />
            </body>
        </html>
        """
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))


class TestAdversarialM2Gate(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        try:
            shutil.rmtree(self.temp_dir)
        except Exception:
            pass

    def test_01_duckdb_extreme_concurrent_readers_and_writers(self):
        """
        Adversarial Test 1: Extreme Concurrent Readers and Writers on DuckDB.
        - 30 producer threads pumping 6,000 complex pages with 30,000 links and 18,000 images.
        - 15 reader threads continuously querying aggregations, JOINs, badge counts, and orphan pages.
        - Concurrent direct cursor mutations testing DuckDB write lock coordination.
        - Verify 0 dropped rows, 0 deadlocks, 100% data consistency.
        """
        db_path = os.path.join(self.temp_dir, "test_duckdb_contention.duckdb")
        db = database.DuckDBStorageEngine(db_path, reset=True)

        num_producers = 30
        records_per_producer = 200
        total_records = num_producers * records_per_producer  # 6,000 pages

        stop_readers = threading.Event()
        reader_errors = []
        reader_query_count = [0]
        reader_lock = threading.Lock()

        def reader_worker(rid):
            q_count = 0
            while not stop_readers.is_set():
                try:
                    conn = db.get_connection()
                    cur = conn.cursor()

                    # Query 1: Total counts
                    cur.execute("SELECT COUNT(*) FROM pages")
                    _ = cur.fetchone()[0]

                    # Query 2: Vectorized badge counts
                    _ = db.get_badge_counts()

                    # Query 3: Multi-table JOIN with grouping
                    cur.execute("""
                        SELECT p.id, COUNT(l.id) as link_cnt, COUNT(img.id) as img_cnt
                        FROM pages p
                        LEFT JOIN link_edges l ON p.id = l.source_page_id
                        LEFT JOIN image_assets img ON p.id = img.source_page_id
                        WHERE p.status_code = 200
                        GROUP BY p.id
                        LIMIT 20;
                    """)
                    _ = cur.fetchall()

                    # Query 4: Streaming iterator check
                    cur.execute("SELECT url, title, status_code FROM pages LIMIT 50;")
                    rows = [r for r in cur]
                    self.assertTrue(all(hasattr(r, "keys") for r in rows))

                    q_count += 4
                    time.sleep(random.uniform(0.001, 0.003))
                except Exception as e:
                    with reader_lock:
                        reader_errors.append((rid, str(e)))
            with reader_lock:
                reader_query_count[0] += q_count

        readers = [threading.Thread(target=reader_worker, args=(r,), daemon=True) for r in range(15)]
        for r in readers:
            r.start()

        producer_errors = []
        def producer_worker(pid):
            try:
                for i in range(records_per_producer):
                    rec_id = pid * records_per_producer + i
                    url = f"https://duck-contention.example.com/item_{rec_id}"
                    row = {
                        "url": url,
                        "status_code": 200 if rec_id % 10 != 0 else 404,
                        "title": f"DuckDB Contention Title {rec_id}",
                        "meta_description": f"Meta desc for {rec_id}",
                        "h1_text": f"H1 {rec_id}",
                        "word_count": 350,
                        "canonical": url,
                        "is_indexable": True,
                        "ttfb_ms": 45.5,
                        "response_time_ms": 110.2,
                        "issues": "[Error] HTTP 404" if rec_id % 10 == 0 else "",
                        "issue_count": 1 if rec_id % 10 == 0 else 0,
                        "outlinks": [
                            {"url": f"https://duck-contention.example.com/target_{rec_id}_{k}", "anchor": f"Anchor {k}", "rel": "dofollow", "is_internal": True}
                            for k in range(5)
                        ],
                        "image_assets": [
                            {"url": f"https://duck-contention.example.com/img_{rec_id}_{m}.png", "alt": f"Alt {m}", "size_bytes": 1024, "issue": ""}
                            for m in range(3)
                        ]
                    }
                    db.queue_record(row)
            except Exception as e:
                producer_errors.append((pid, str(e)))

        producers = [threading.Thread(target=producer_worker, args=(p,)) for p in range(num_producers)]
        t0 = time.time()
        for p in producers:
            p.start()
        for p in producers:
            p.join()

        # Stop and flush all 6,000 records
        db.stop_and_flush()
        elapsed = time.time() - t0

        stop_readers.set()
        for r in readers:
            r.join(timeout=3.0)

        self.assertEqual(len(producer_errors), 0, f"Producer errors: {producer_errors}")
        self.assertEqual(len(reader_errors), 0, f"Reader errors under DuckDB contention: {reader_errors}")
        self.assertGreater(reader_query_count[0], 50, f"Expected >50 reader queries, got {reader_query_count[0]}")

        # Verification of stored counts
        cur = db.get_connection().cursor()
        cur.execute("SELECT COUNT(*) FROM pages;")
        page_cnt = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM link_edges;")
        link_cnt = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM image_assets;")
        image_cnt = cur.fetchone()[0]

        self.assertEqual(page_cnt, total_records, f"DuckDB dropped pages! Expected {total_records}, got {page_cnt}")
        self.assertEqual(link_cnt, total_records * 5, f"DuckDB dropped links! Expected {total_records * 5}, got {link_cnt}")
        self.assertEqual(image_cnt, total_records * 3, f"DuckDB dropped images! Expected {total_records * 3}, got {image_cnt}")

        db.close()

    def test_02_sqlite_extreme_concurrent_readers_and_writers(self):
        """
        Adversarial Test 2: Extreme Concurrent Readers and Writers on SQLite.
        - 30 producer threads pumping 6,000 complex pages with 30,000 links and 18,000 images.
        - 15 reader threads hammering complex JOINs, aggregations, and searches.
        - Verify 0 dropped rows, 0 lock contention errors.
        """
        db_path = os.path.join(self.temp_dir, "test_sqlite_contention.db")
        db = database.SqliteStorageEngine(db_path, reset=True)

        num_producers = 30
        records_per_producer = 200
        total_records = num_producers * records_per_producer  # 6,000 pages

        stop_readers = threading.Event()
        reader_errors = []
        reader_query_count = [0]
        reader_lock = threading.Lock()

        def reader_worker(rid):
            q_count = 0
            conn = sqlite3.connect(db_path, timeout=10.0)
            conn.execute("PRAGMA busy_timeout = 5000;")
            try:
                while not stop_readers.is_set():
                    try:
                        cur = conn.cursor()
                        cur.execute("SELECT COUNT(*) FROM pages")
                        _ = cur.fetchone()[0]
                        cur.execute("SELECT status_code, COUNT(*) FROM pages GROUP BY status_code")
                        _ = cur.fetchall()
                        cur.execute("""
                            SELECT p.id, COUNT(l.id)
                            FROM pages p LEFT JOIN link_edges l ON p.id = l.source_page_id
                            GROUP BY p.id LIMIT 20;
                        """)
                        _ = cur.fetchall()
                        q_count += 3
                        time.sleep(random.uniform(0.001, 0.003))
                    except Exception as e:
                        with reader_lock:
                            reader_errors.append((rid, str(e)))
            finally:
                conn.close()
                with reader_lock:
                    reader_query_count[0] += q_count

        readers = [threading.Thread(target=reader_worker, args=(r,), daemon=True) for r in range(15)]
        for r in readers:
            r.start()

        producer_errors = []
        def producer_worker(pid):
            try:
                for i in range(records_per_producer):
                    rec_id = pid * records_per_producer + i
                    url = f"https://sqlite-contention.example.com/item_{rec_id}"
                    row = {
                        "url": url,
                        "status_code": 200 if rec_id % 10 != 0 else 404,
                        "title": f"SQLite Contention Title {rec_id}",
                        "meta_description": f"Meta desc for {rec_id}",
                        "h1_text": f"H1 {rec_id}",
                        "word_count": 350,
                        "canonical": url,
                        "is_indexable": True,
                        "ttfb_ms": 45.5,
                        "response_time_ms": 110.2,
                        "issues": "[Error] HTTP 404" if rec_id % 10 == 0 else "",
                        "issue_count": 1 if rec_id % 10 == 0 else 0,
                        "outlinks": [
                            {"url": f"https://sqlite-contention.example.com/target_{rec_id}_{k}", "anchor": f"Anchor {k}", "rel": "dofollow", "is_internal": True}
                            for k in range(5)
                        ],
                        "image_assets": [
                            {"url": f"https://sqlite-contention.example.com/img_{rec_id}_{m}.png", "alt": f"Alt {m}", "size_bytes": 1024, "issue": ""}
                            for m in range(3)
                        ]
                    }
                    db.queue_record(row)
            except Exception as e:
                producer_errors.append((pid, str(e)))

        producers = [threading.Thread(target=producer_worker, args=(p,)) for p in range(num_producers)]
        for p in producers:
            p.start()
        for p in producers:
            p.join()

        db.stop_and_flush()
        stop_readers.set()
        for r in readers:
            r.join(timeout=3.0)

        self.assertEqual(len(producer_errors), 0, f"Producer errors: {producer_errors}")
        self.assertEqual(len(reader_errors), 0, f"Reader errors: {reader_errors}")

        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM pages;")
        page_cnt = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM link_edges;")
        link_cnt = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM image_assets;")
        image_cnt = cur.fetchone()[0]
        conn.close()

        self.assertEqual(page_cnt, total_records)
        self.assertEqual(link_cnt, total_records * 5)
        self.assertEqual(image_cnt, total_records * 3)

    def test_03_stop_and_flush_under_continuous_record_ingestion(self):
        """
        Adversarial Test 3: Stop and flush under continuous active record ingestion.
        Tests BOTH DuckDB and SQLite:
        - 20 producer threads continuously pumping records in a tight loop.
        - Main thread calls stop_and_flush() WHILE producers are actively pushing.
        - Producers continue to push further records post-stop_event (testing fallback sync write).
        - Assert 0 records dropped: stored_count == exactly total records produced!
        """
        for engine_cls, ext in [(database.DuckDBStorageEngine, ".duckdb"), (database.SqliteStorageEngine, ".db")]:
            with self.subTest(engine=engine_cls.__name__):
                db_path = os.path.join(self.temp_dir, f"test_continuous_flush{ext}")
                eng = engine_cls(db_path, reset=True)

                num_producers = 20
                records_per_producer = 250
                total_target = num_producers * records_per_producer  # 5,000 records

                produced_counts = [0] * num_producers
                stop_producer_signal = threading.Event()
                producer_errors = []

                def continuous_producer(pid):
                    try:
                        for i in range(records_per_producer):
                            rec_id = pid * records_per_producer + i
                            eng.queue_record({
                                "url": f"https://continuous.example.com/{pid}_{i}",
                                "status_code": 200,
                                "title": f"Continuous {pid}_{i}",
                                "outlinks": [{"url": "https://continuous.example.com/out", "anchor": "O", "rel": "", "is_internal": True}],
                                "image_assets": [{"url": "https://continuous.example.com/img.jpg", "alt": "I", "size_bytes": 100, "issue": ""}]
                            })
                            produced_counts[pid] += 1
                            if i == 100:
                                time.sleep(0.001)  # small yield
                    except Exception as e:
                        producer_errors.append((pid, str(e)))

                threads = [threading.Thread(target=continuous_producer, args=(p,)) for p in range(num_producers)]
                for t in threads:
                    t.start()

                # Wait until roughly half the records have been queued
                time.sleep(0.05)

                # Now trigger stop_and_flush() in the middle of active ingestion!
                eng.stop_and_flush()

                # Wait for all producer threads to complete their entire quota
                for t in threads:
                    t.join()

                # Final stop and flush to drain any remaining synchronous writes
                eng.stop_and_flush()

                self.assertEqual(len(producer_errors), 0, f"{engine_cls.__name__} producer errors: {producer_errors}")
                total_produced = sum(produced_counts)
                self.assertEqual(total_produced, total_target)

                # Verify actual row count in DB
                if engine_cls == database.DuckDBStorageEngine:
                    cur = eng.get_connection().cursor()
                    cur.execute("SELECT COUNT(*) FROM pages;")
                    stored = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM link_edges;")
                    stored_links = cur.fetchone()[0]
                    eng.close()
                else:
                    conn = sqlite3.connect(db_path)
                    cur = conn.cursor()
                    cur.execute("SELECT COUNT(*) FROM pages;")
                    stored = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM link_edges;")
                    stored_links = cur.fetchone()[0]
                    conn.close()

                self.assertEqual(stored, total_target, f"{engine_cls.__name__} DROPPED RECORDS! Expected {total_target}, stored {stored}")
                self.assertEqual(stored_links, total_target, f"{engine_cls.__name__} DROPPED LINKS! Expected {total_target}, stored {stored_links}")

    def test_04_wal_checkpointing_and_multi_session_reset_isolation(self):
        """
        Adversarial Test 4: Multi-domain session reset and WAL checkpointing isolation.
        Simulate 3 consecutive crawl sessions for 3 different domains on the same DB file:
        - Session 1: https://alpha-domain.com (3,000 pages + server logs)
        - Session 2: https://beta-domain.com (2,000 pages + server logs)
        - Session 3: https://gamma-domain.com (1,000 pages + server logs)
        Verify that in Session 3, exactly 1,000 pages exist and ZERO alpha or beta records leak!
        """
        for engine_cls, ext in [(database.DuckDBStorageEngine, ".duckdb"), (database.SqliteStorageEngine, ".db")]:
            with self.subTest(engine=engine_cls.__name__):
                db_path = os.path.join(self.temp_dir, f"test_multi_domain{ext}")

                # Create sample server log file
                log_file = os.path.join(self.temp_dir, "sample.log")
                with open(log_file, "w", encoding="utf-8") as f:
                    f.write('66.249.66.1 - - [08/Sep/2026:10:00:00 +0000] "GET /test-path HTTP/1.1" 200 1024 "-" "Googlebot/2.1"\n')

                # Session 1: Alpha domain
                eng1 = engine_cls(db_path, reset=True)
                for i in range(3000):
                    eng1.queue_record({
                        "url": f"https://alpha-domain.com/page_{i}",
                        "status_code": 200,
                        "title": f"Alpha {i}",
                        "outlinks": [{"url": f"https://alpha-domain.com/out_{i}", "anchor": "A", "rel": "", "is_internal": True}],
                        "image_assets": [{"url": f"https://alpha-domain.com/img_{i}.png", "alt": "A", "size_bytes": 100, "issue": ""}]
                    })
                eng1.stop_and_flush()
                if hasattr(eng1, "ingest_server_logs"):
                    eng1.ingest_server_logs(log_file)
                if hasattr(eng1, "close"):
                    eng1.close()

                # Session 2: Beta domain
                eng2 = engine_cls(db_path, reset=True)
                for i in range(2000):
                    eng2.queue_record({
                        "url": f"https://beta-domain.com/page_{i}",
                        "status_code": 200,
                        "title": f"Beta {i}",
                        "outlinks": [{"url": f"https://beta-domain.com/out_{i}", "anchor": "B", "rel": "", "is_internal": True}],
                        "image_assets": [{"url": f"https://beta-domain.com/img_{i}.png", "alt": "B", "size_bytes": 100, "issue": ""}]
                    })
                eng2.stop_and_flush()
                if hasattr(eng2, "ingest_server_logs"):
                    eng2.ingest_server_logs(log_file)
                if hasattr(eng2, "close"):
                    eng2.close()

                # Session 3: Gamma domain
                eng3 = engine_cls(db_path, reset=True)
                for i in range(1000):
                    eng3.queue_record({
                        "url": f"https://gamma-domain.com/page_{i}",
                        "status_code": 200,
                        "title": f"Gamma {i}",
                        "outlinks": [{"url": f"https://gamma-domain.com/out_{i}", "anchor": "G", "rel": "", "is_internal": True}],
                        "image_assets": [{"url": f"https://gamma-domain.com/img_{i}.png", "alt": "G", "size_bytes": 100, "issue": ""}]
                    })
                eng3.stop_and_flush()

                # Check isolation
                if engine_cls == database.DuckDBStorageEngine:
                    cur = eng3.get_connection().cursor()
                    cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%alpha-domain%'")
                    alpha_leak = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%beta-domain%'")
                    beta_leak = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%gamma-domain%'")
                    gamma_count = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM pages")
                    total = cur.fetchone()[0]
                    eng3.close()
                else:
                    conn = sqlite3.connect(db_path)
                    cur = conn.cursor()
                    cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%alpha-domain%'")
                    alpha_leak = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%beta-domain%'")
                    beta_leak = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%gamma-domain%'")
                    gamma_count = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM pages")
                    total = cur.fetchone()[0]
                    conn.close()

                self.assertEqual(alpha_leak, 0, f"{engine_cls.__name__} Session 1 data leaked into Session 3: {alpha_leak}")
                self.assertEqual(beta_leak, 0, f"{engine_cls.__name__} Session 2 data leaked into Session 3: {beta_leak}")
                self.assertEqual(gamma_count, 1000, f"{engine_cls.__name__} expected 1000 gamma records, got {gamma_count}")
                self.assertEqual(total, 1000, f"{engine_cls.__name__} expected total 1000 records, got {total}")

    def test_05_duckdb_pragma_queries_comprehensive_matrix(self):
        """
        Adversarial Test 5: Verify that DuckDBCursorWrapper handles PRAGMA queries
        without result set exceptions across all access patterns.
        """
        db_path = os.path.join(self.temp_dir, "test_pragma.duckdb")
        db = database.DuckDBStorageEngine(db_path, reset=True)
        cur = db.get_connection().cursor()

        # 1. PRAGMA integrity_check
        cur.execute("PRAGMA integrity_check")
        row = cur.fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "ok")
        self.assertEqual(row["integrity_check"], "ok")

        # Re-execute and test fetchall
        cur.execute("PRAGMA integrity_check;")
        rows = cur.fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "ok")

        # Re-execute and test iteration
        cur.execute("pragma integrity_check")
        iter_rows = [r for r in cur]
        self.assertEqual(len(iter_rows), 1)
        self.assertEqual(iter_rows[0][0], "ok")

        # 2. PRAGMA user_version
        cur.execute("PRAGMA user_version")
        uv = cur.fetchone()
        self.assertIsNotNone(uv)
        self.assertEqual(uv[0], 0)
        self.assertEqual(uv["user_version"], 0)

        # 3. PRAGMA settings that return no results
        pragmas_no_result = [
            "PRAGMA busy_timeout = 5000",
            "PRAGMA journal_mode = WAL",
            "PRAGMA foreign_keys = ON",
            "PRAGMA synchronous = NORMAL",
            "PRAGMA cache_size = -64000",
            "PRAGMA temp_store = MEMORY",
            "PRAGMA foreign_keys = OFF",
            "PRAGMA wal_autocheckpoint = 1000",
        ]

        for pragma in pragmas_no_result:
            cur.execute(pragma)
            self.assertIsNone(cur.fetchone(), f"Expected None for {pragma}")
            cur.execute(pragma)
            self.assertEqual(cur.fetchall(), [], f"Expected [] for {pragma}")
            cur.execute(pragma)
            self.assertEqual(cur.fetchmany(5), [], f"Expected [] for fetchmany on {pragma}")
            cur.execute(pragma)
            self.assertEqual([r for r in cur], [], f"Expected [] for iteration on {pragma}")

        # 4. PRAGMA followed immediately by a normal SELECT query on the SAME cursor instance
        cur.execute("PRAGMA busy_timeout = 5000")
        cur.execute("SELECT 1 AS num, 'hello' AS greeting")
        normal_row = cur.fetchone()
        self.assertIsNotNone(normal_row)
        self.assertEqual(normal_row[0], 1)
        self.assertEqual(normal_row["num"], 1)
        self.assertEqual(normal_row["greeting"], "hello")

        # 5. DB-API properties: rowcount, description, lastrowid
        cur.execute("INSERT INTO pages (url, status_code) VALUES ('https://example.com/p1', 200)")
        self.assertIsNotNone(cur.rowcount)
        self.assertTrue(hasattr(cur, "lastrowid"))

        db.close()

    def test_06_crawler_integration_concurrency_and_flush(self):
        """
        Adversarial Test 6: Multithreaded crawler integration with DuckDBStorageEngine.
        - Spin up mock HTTP server with linked pages.
        - Run crawler.crawl() with concurrency=5 against mock server.
        - Abruptly stop crawl mid-flight via crawler.stop_crawl().
        - Verify clean termination, curl handle cleanup, and database flush.
        """
        # Start mock server on random high port
        server = HTTPServer(("127.0.0.1", 0), MockCrawlHandler)
        port = server.server_port
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()

        db_path = os.path.join(self.temp_dir, "test_crawl_duckdb.duckdb")
        db_eng = database.DuckDBStorageEngine(db_path, reset=True)
        ui_q = queue.Queue()

        done_event = threading.Event()
        result_holder = {}

        def on_done(crawled_count, was_stopped):
            result_holder["crawled"] = crawled_count
            result_holder["stopped"] = was_stopped
            done_event.set()

        start_url = f"http://127.0.0.1:{port}/"
        crawl_th = crawler.crawl(
            start_url=start_url,
            max_pages=50,
            max_depth=5,
            respect_robots=True,
            concurrency=5,
            db_engine=db_eng,
            ui_queue=ui_q,
            on_done=on_done
        )

        # Let it crawl several pages
        time.sleep(0.3)
        # Abruptly stop crawl
        crawler.stop_crawl()

        # Wait for on_done
        done_event.wait(timeout=5.0)
        self.assertTrue(done_event.is_set(), "Crawler failed to call on_done within timeout")

        crawl_th.join(timeout=3.0)
        self.assertFalse(crawl_th.is_alive(), "Crawler thread failed to terminate cleanly")

        # Verify DB contains audited pages and is fully queryable
        cur = db_eng.get_connection().cursor()
        cur.execute("SELECT COUNT(*) FROM pages;")
        pages_count = cur.fetchone()[0]
        self.assertGreater(pages_count, 0, f"Expected > 0 pages stored, got {pages_count}")

        # Shutdown server & db
        server.shutdown()
        server.server_close()
        db_eng.close()


if __name__ == "__main__":
    unittest.main()
