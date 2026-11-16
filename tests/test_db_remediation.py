# tests/test_db_remediation.py
# Automated Reproduction and Verification Suite for Milestone 2:
# Database, Persistence, and Concurrency Subsystem Remediation
# Covers DEF-DB-02 through DEF-DB-15

import os
import sys
import tempfile
import time
import threading
import sqlite3
import unittest
import queue

# Ensure boost-it-local-py is in sys.path
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import database


class TestDatabaseRemediation(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        try:
            shutil.rmtree(self.temp_dir)
        except Exception:
            pass

    def test_def_db_02_sqlite_batch_writer_retry_and_zero_drop(self):
        """
        DEF-DB-02: When _flush_batch_with_retry encounters lock contention,
        it must not silently drop batch = []. Uncommitted records must be kept
        or retried until confirmed committed.
        """
        db_path = os.path.join(self.temp_dir, "test_def_db_02.db")
        eng = database.SqliteStorageEngine(db_path, reset=True)

        # Produce 1,500 records while reader threads hold read transactions
        stop_readers = threading.Event()
        reader_errors = []

        def busy_reader():
            conn = sqlite3.connect(db_path, timeout=5.0)
            while not stop_readers.is_set():
                try:
                    cur = conn.cursor()
                    cur.execute("SELECT count(*) FROM pages")
                    _ = cur.fetchone()
                    time.sleep(0.001)
                except Exception as e:
                    reader_errors.append(str(e))
            conn.close()

        readers = [threading.Thread(target=busy_reader) for _ in range(5)]
        for r in readers:
            r.start()

        for i in range(1500):
            eng.queue_record({
                "url": f"https://example.com/item_{i}",
                "status_code": 200,
                "title": f"Title {i}",
                "outlinks": [{"url": f"https://example.com/out_{i}", "anchor": "A", "rel": "", "is_internal": True}],
                "image_assets": [{"url": f"https://example.com/img_{i}.png", "alt": "A", "size_bytes": 100, "issue": ""}]
            })

        # Signal readers to stop BEFORE flushing to prevent deadlock (AUD-TST-02)
        stop_readers.set()
        eng.stop_and_flush()
        for r in readers:
            r.join()

        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM pages")
        saved_pages = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM link_edges")
        saved_links = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM image_assets")
        saved_images = cur.fetchone()[0]
        conn.close()

        self.assertEqual(saved_pages, 1500, f"DEF-DB-02: Expected 1500 pages, got {saved_pages}")
        self.assertEqual(saved_links, 1500, f"DEF-DB-02: Expected 1500 links, got {saved_links}")
        self.assertEqual(saved_images, 1500, f"DEF-DB-02: Expected 1500 images, got {saved_images}")

    def test_def_db_03_duckdb_batch_poisoning_isolation(self):
        """
        DEF-DB-03: Single bad record inside a 500-record batch in DuckDB must be
        isolated rather than rolling back and discarding all 499 healthy records.
        """
        db_path = os.path.join(self.temp_dir, "test_def_db_03.duckdb")
        eng = database.DuckDBStorageEngine(db_path, reset=True)

        batch = []
        for i in range(499):
            batch.append({
                "url": f"https://example.com/healthy_{i}",
                "status_code": 200,
                "title": f"Healthy {i}",
                "response_time_ms": 50.0
            })
        # Poison record: non-numeric status_code cannot be bound to the INTEGER column
        # (non-numeric response_time_ms is now coerced to 0.0 by the writer, so it is no longer poison)
        batch.insert(250, {
            "url": "https://example.com/poisoned_bad_row",
            "status_code": "NOT_AN_INTEGER",
            "response_time_ms": 50.0
        })

        # Process through internal flush mechanism
        for row in batch:
            eng.queue_record(row)
        eng.stop_and_flush()

        conn = eng.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM pages")
        total_pages = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM pages WHERE url = 'https://example.com/poisoned_bad_row'")
        bad_count = cur.fetchone()[0]
        eng.close()

        self.assertEqual(total_pages, 499, f"DEF-DB-03: Expected 499 healthy pages committed, got {total_pages}")
        self.assertEqual(bad_count, 0, "DEF-DB-03: Poisoned bad row must not be committed")

    def test_def_db_04_cross_session_leakage_duckdb_and_sqlite(self):
        """
        DEF-DB-04: In _init_db(reset=True), DROP server_logs, pages, link_edges,
        image_assets and sequences so historical data does not leak into a new session.
        """
        # Part A: DuckDB server_logs leak
        duck_path = os.path.join(self.temp_dir, "test_def_db_04.duckdb")
        eng1 = database.DuckDBStorageEngine(duck_path, reset=True)
        eng1.save_page({"url": "https://domain-a.com/page1", "status_code": 200})
        eng1.get_duckdb_conn().execute(
            "INSERT INTO server_logs (id, path, is_bot, bot_name, status_code, timestamp) "
            "VALUES (1, '/page1', true, 'Googlebot', 200, CURRENT_TIMESTAMP);"
        )
        eng1.close()

        # Session 2 with reset=True
        eng2 = database.DuckDBStorageEngine(duck_path, reset=True)
        eng2.save_page({"url": "https://domain-b.com/home", "status_code": 200})
        orphans = eng2.get_orphan_pages()
        eng2.close()

        self.assertEqual(len(orphans), 0, f"DEF-DB-04: Domain A server logs leaked into Domain B session: {orphans}")

        # Part B: SQLite DDL commit on reset=True
        sqlite_path = os.path.join(self.temp_dir, "test_def_db_04.db")
        s1 = database.SqliteStorageEngine(sqlite_path, reset=True)
        for i in range(100):
            s1.queue_record({"url": f"https://example.com/s1_{i}", "status_code": 200, "title": f"S1 {i}"})
        s1.stop_and_flush()

        s2 = database.SqliteStorageEngine(sqlite_path, reset=True)
        for i in range(50):
            s2.queue_record({"url": f"https://example.com/s2_{i}", "status_code": 200, "title": f"S2 {i}"})
        s2.stop_and_flush()

        conn = sqlite3.connect(sqlite_path)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%s1_%'")
        s1_leaked = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM pages")
        s2_total = cur.fetchone()[0]
        conn.close()

        self.assertEqual(s1_leaked, 0, f"DEF-DB-04: SQLite reset=True leaked S1 records: {s1_leaked}")
        self.assertEqual(s2_total, 50, f"DEF-DB-04: SQLite expected 50 records, got {s2_total}")

    def test_def_db_05_trailing_slash_and_query_normalization_in_orphan_pages(self):
        """
        DEF-DB-05: Normalize trailing slashes, case, and query parameters in get_orphan_pages().
        Also exclude static assets (.webp, .avif, .pdf, .xml, .txt).
        """
        db_path = os.path.join(self.temp_dir, "test_def_db_05.duckdb")
        log_path = os.path.join(self.temp_dir, "access.log")
        eng = database.DuckDBStorageEngine(db_path, reset=True)

        # Crawled pages
        eng.save_page({"url": "https://example.com/about/", "status_code": 200})
        eng.save_page({"url": "https://example.com/products?utm_source=google", "status_code": 200})
        eng.save_page({"url": "https://example.com/", "status_code": 200})

        # Server log entries
        # 1. /about (no trailing slash) -> should match https://example.com/about/ (NOT orphan)
        # 2. /products/ (trailing slash) -> should match https://example.com/products (NOT orphan)
        # 3. / (root) -> should match https://example.com/ (NOT orphan)
        # 4. /assets/image.webp -> static asset, must be excluded (NOT orphan)
        # 5. /assets/hero.avif -> static asset, must be excluded (NOT orphan)
        # 6. /manual.pdf -> static asset, must be excluded (NOT orphan)
        # 7. /sitemap.xml -> static asset, must be excluded (NOT orphan)
        # 8. /robots.txt -> static asset, must be excluded (NOT orphan)
        # 9. /real-orphan-page -> NOT crawled, genuine orphan (MUST be in orphan report)
        log_lines = [
            '66.249.66.1 - - [04/Sep/2026:10:00:00 +0000] "GET /about HTTP/1.1" 200 4500 "-" "Googlebot/2.1"',
            '66.249.66.1 - - [04/Sep/2026:10:01:00 +0000] "GET /products/ HTTP/1.1" 200 4500 "-" "Googlebot/2.1"',
            '66.249.66.1 - - [04/Sep/2026:10:02:00 +0000] "GET / HTTP/1.1" 200 4500 "-" "Googlebot/2.1"',
            '66.249.66.1 - - [04/Sep/2026:10:03:00 +0000] "GET /assets/image.webp HTTP/1.1" 200 12000 "-" "Googlebot/2.1"',
            '66.249.66.1 - - [04/Sep/2026:10:04:00 +0000] "GET /assets/hero.avif HTTP/1.1" 200 15000 "-" "Googlebot/2.1"',
            '66.249.66.1 - - [04/Sep/2026:10:05:00 +0000] "GET /manual.pdf HTTP/1.1" 200 80000 "-" "Googlebot/2.1"',
            '66.249.66.1 - - [04/Sep/2026:10:06:00 +0000] "GET /sitemap.xml HTTP/1.1" 200 3000 "-" "Googlebot/2.1"',
            '66.249.66.1 - - [04/Sep/2026:10:07:00 +0000] "GET /robots.txt HTTP/1.1" 200 500 "-" "Googlebot/2.1"',
            '66.249.66.1 - - [04/Sep/2026:10:08:00 +0000] "GET /real-orphan-page HTTP/1.1" 200 6000 "-" "Googlebot/2.1"',
        ]
        with open(log_path, "w", encoding="utf-8") as f:
            for line in log_lines:
                f.write(line + "\n")

        eng.ingest_server_logs(log_path)
        orphans = eng.get_orphan_pages()
        orphan_paths = [r[0] for r in orphans]
        eng.close()

        self.assertNotIn("/about", orphan_paths, "/about falsely reported as orphan")
        self.assertNotIn("/products/", orphan_paths, "/products/ falsely reported as orphan")
        self.assertNotIn("/", orphan_paths, "/ falsely reported as orphan")
        self.assertNotIn("/assets/image.webp", orphan_paths, ".webp was not excluded")
        self.assertNotIn("/assets/hero.avif", orphan_paths, ".avif was not excluded")
        self.assertNotIn("/manual.pdf", orphan_paths, ".pdf was not excluded")
        self.assertNotIn("/sitemap.xml", orphan_paths, ".xml was not excluded")
        self.assertNotIn("/robots.txt", orphan_paths, ".txt was not excluded")
        self.assertIn("/real-orphan-page", orphan_paths, "Genuine orphan /real-orphan-page was not detected")

    def test_def_db_06_pragma_interception_result_sets(self):
        """
        DEF-DB-06: DuckDBCursorWrapper.execute('PRAGMA ...') must not crash subsequent
        fetchone(), fetchall(), fetchmany(), or cursor iteration with InvalidInputException.
        """
        db_path = os.path.join(self.temp_dir, "test_def_db_06.duckdb")
        eng = database.DuckDBStorageEngine(db_path, reset=True)
        cur = eng.get_connection().cursor()

        # PRAGMA integrity_check
        cur.execute("PRAGMA integrity_check")
        row = cur.fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "ok")

        cur.execute("PRAGMA integrity_check")
        rows = cur.fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "ok")

        # Other PRAGMA queries
        cur.execute("PRAGMA foreign_keys = OFF;")
        self.assertIsNone(cur.fetchone())
        self.assertEqual(cur.fetchall(), [])
        self.assertEqual(cur.fetchmany(5), [])

        cur.execute("PRAGMA busy_timeout = 5000;")
        iter_results = [r for r in cur]
        self.assertEqual(len(iter_results), 0)
        eng.close()

    def test_def_db_08_streaming_fetch_iterator(self):
        """
        DEF-DB-08: DuckDBCursorWrapper.__iter__ must provide memory-efficient
        chunked streaming rather than eager fetchall() buffer materialization.
        """
        db_path = os.path.join(self.temp_dir, "test_def_db_08.duckdb")
        eng = database.DuckDBStorageEngine(db_path, reset=True)

        for i in range(1200):
            eng.queue_record({"url": f"https://example.com/page_{i}", "status_code": 200, "title": f"Title {i}"})
        eng.stop_and_flush()

        conn = eng.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT url, title, status_code FROM pages ORDER BY id ASC")

        count = 0
        for row in cur:
            self.assertTrue(row["url"].startswith("https://example.com/page_"))
            self.assertEqual(row["status_code"], 200)
            count += 1

        self.assertEqual(count, 1200)
        eng.close()

    def test_def_db_10_draining_in_flight_records_on_stop_and_flush(self):
        """
        DEF-DB-10: Records queued after or during stop_and_flush must be safely
        persisted rather than dropped in a terminated queue.
        """
        # DuckDB test
        duck_path = os.path.join(self.temp_dir, "test_def_db_10.duckdb")
        eng = database.DuckDBStorageEngine(duck_path, reset=True)
        eng.stop_and_flush()

        # Lagging worker queues record after stop_and_flush
        eng.queue_record({"url": "https://example.com/lagging_duck", "status_code": 200, "title": "Lagging Duck"})
        
        conn = eng.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM pages WHERE url = 'https://example.com/lagging_duck'")
        cnt = cur.fetchone()[0]
        eng.close()
        self.assertEqual(cnt, 1, "DEF-DB-10 DuckDB: Lagging record was not saved")

        # SQLite test
        sqlite_path = os.path.join(self.temp_dir, "test_def_db_10.db")
        s = database.SqliteStorageEngine(sqlite_path, reset=True)
        s.stop_and_flush()

        # Lagging worker queues record after stop_and_flush
        s.queue_record({"url": "https://example.com/lagging_sqlite", "status_code": 200, "title": "Lagging SQLite"})

        s_conn = s.get_connection()
        s_cur = s_conn.cursor()
        s_cur.execute("SELECT COUNT(*) FROM pages WHERE url = 'https://example.com/lagging_sqlite'")
        s_cnt = s_cur.fetchone()[0]
        s_conn.close()
        self.assertEqual(s_cnt, 1, "DEF-DB-10 SQLite: Lagging record was not saved")

    def test_def_db_11_bounded_write_queue(self):
        """
        DEF-DB-11: Bounded write_queue to provide backpressure and prevent memory exhaustion.
        """
        duck_path = os.path.join(self.temp_dir, "test_def_db_11.duckdb")
        duck_eng = database.DuckDBStorageEngine(duck_path, reset=True)
        self.assertGreater(duck_eng.write_queue.maxsize, 0, "DuckDB write_queue must be bounded")
        duck_eng.close()

        sqlite_path = os.path.join(self.temp_dir, "test_def_db_11.db")
        sqlite_eng = database.SqliteStorageEngine(sqlite_path, reset=True)
        self.assertGreater(sqlite_eng.write_queue.maxsize, 0, "SQLite write_queue must be bounded")
        sqlite_eng.stop_and_flush()

    def test_def_db_13_apache_clf_and_extended_bot_detection(self):
        """
        DEF-DB-13: Apache Common Log Format (CLF) and extended formats must correctly
        identify bot hits by IP and User-Agent, including BingPreview.
        """
        db_path = os.path.join(self.temp_dir, "test_def_db_13.duckdb")
        log_path = os.path.join(self.temp_dir, "clf_test.log")
        eng = database.DuckDBStorageEngine(db_path, reset=True)

        lines = [
            # Apache CLF line with Googlebot IP
            '66.249.66.1 - - [04/Sep/2026:10:00:00 +0000] "GET /page1 HTTP/1.1" 200 4500',
            # Apache CLF line with Bingbot IP
            '157.55.39.1 - - [04/Sep/2026:10:01:00 +0000] "GET /page2 HTTP/1.1" 200 3200',
            # Apache Combined line with BingPreview User-Agent
            '1.2.3.4 - - [04/Sep/2026:10:02:00 +0000] "GET /page3 HTTP/1.1" 200 4500 "-" "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/534+ (KHTML, like Gecko) BingPreview/1.0b"',
            # Apache Combined line with standard browser
            '1.2.3.4 - - [04/Sep/2026:10:03:00 +0000] "GET /page4 HTTP/1.1" 200 4500 "-" "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36"',
        ]
        with open(log_path, "w", encoding="utf-8") as f:
            for line in lines:
                f.write(line + "\n")

        kpis = eng.ingest_server_logs(log_path)
        self.assertEqual(kpis["total_hits"], 4)
        # Googlebot hit
        self.assertGreaterEqual(kpis["bot_hits"], 1)

        conn = eng.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT path, is_bot, bot_name FROM server_logs ORDER BY path ASC")
        rows = cur.fetchall()
        eng.close()

        row_map = {r["path"]: (r["is_bot"], r["bot_name"]) for r in rows}
        self.assertTrue(row_map["/page1"][0], "/page1 with Googlebot IP must be is_bot=True")
        self.assertEqual(row_map["/page1"][1], "Googlebot")

        self.assertTrue(row_map["/page2"][0], "/page2 with Bingbot IP must be is_bot=True")
        self.assertEqual(row_map["/page2"][1], "Bingbot")

        self.assertTrue(row_map["/page3"][0], "/page3 with BingPreview must be is_bot=True")
        self.assertEqual(row_map["/page3"][1], "Bingbot")

        self.assertFalse(row_map["/page4"][0], "/page4 with Chrome browser must be is_bot=False")
        self.assertEqual(row_map["/page4"][1], "Human / Browser")

    def test_def_db_14_duckdb_connection_write_lock_synchronization(self):
        """
        DEF-DB-14: DuckDBConnectionWrapper and DuckDBCursorWrapper synchronize
        with write_lock to ensure thread-safety on write operations.
        """
        db_path = os.path.join(self.temp_dir, "test_def_db_14.duckdb")
        eng = database.DuckDBStorageEngine(db_path, reset=True)
        conn = eng.get_connection()
        self.assertIsNotNone(conn._write_lock)

        cur = conn.cursor()
        self.assertIsNotNone(cur._write_lock)
        # Execute write statement through connection wrapper
        cur.execute("CREATE TABLE test_lock (id INT, name VARCHAR);")
        cur.execute("INSERT INTO test_lock VALUES (1, 'locked_write');")
        cur.execute("SELECT name FROM test_lock WHERE id = 1")
        val = cur.fetchone()[0]
        self.assertEqual(val, "locked_write")
        eng.close()

    def test_def_db_15_duckdb_cursor_db_api_properties(self):
        """
        DEF-DB-15: DuckDBCursorWrapper provides standard PEP 249 rowcount and lastrowid properties.
        """
        db_path = os.path.join(self.temp_dir, "test_def_db_15.duckdb")
        eng = database.DuckDBStorageEngine(db_path, reset=True)
        cur = eng.get_connection().cursor()

        self.assertTrue(hasattr(cur, "rowcount"), "DuckDBCursorWrapper missing rowcount")
        self.assertTrue(hasattr(cur, "lastrowid"), "DuckDBCursorWrapper missing lastrowid")

        cur.execute("SELECT * FROM pages")
        self.assertIsNotNone(cur.rowcount)
        self.assertIsNone(cur.lastrowid)
        eng.close()


if __name__ == "__main__":
    unittest.main()
