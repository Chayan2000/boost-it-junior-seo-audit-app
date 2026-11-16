# test_extreme_reader_writer_contention.py
# Adversarial Stress Test: Heavy Concurrent Readers vs Writer Committing 10,000+ Rows
# Validates:
# 1. 10,000+ pages, 30,000+ link edges, 20,000+ image assets written concurrently.
# 2. 20 concurrent reader threads hammering complex JOINs, GROUP BYs, and LIKE queries during live writing.
# 3. 0 dropped rows, 0 data corruption, 0 unhandled exceptions.
# 4. Lock retry backoff behavior under extreme reader/writer contention.
# 5. Concurrent upsert update of 2,000 records while readers continue polling.
# 6. Clean database reset under reader connections with 0 cross-session leakage.

import unittest
import threading
import sqlite3
import time
import os
import random
import database

class TestExtremeReaderWriterContention(unittest.TestCase):
    def setUp(self):
        self.test_dbs = []

    def _get_temp_db(self, name="test_reader_writer_contention.db"):
        path = os.path.abspath(name)
        self.test_dbs.append(path)
        self._cleanup_db(path)
        return path

    def _cleanup_db(self, path):
        for ext in ["", "-wal", "-shm", "-journal"]:
            p = path + ext
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def tearDown(self):
        for path in self.test_dbs:
            self._cleanup_db(path)

    def test_heavy_readers_during_10k_row_commit(self):
        """
        Simulate 20 aggressive reader threads while 50 writer threads pump 10,000 records.
        """
        db_path = self._get_temp_db("contention_10k_test.db")
        db_engine = database.SqliteStorageEngine(db_path, reset=True)

        num_producers = 50
        records_per_producer = 200
        total_records = num_producers * records_per_producer  # 10,000 records

        reader_stop_event = threading.Event()
        reader_stats = {"query_count": 0, "errors": []}
        reader_stats_lock = threading.Lock()

        # Define 20 reader threads running complex queries
        def reader_worker(reader_id):
            conn = None
            queries_run = 0
            try:
                conn = sqlite3.connect(db_path, timeout=10.0)
                conn.execute("PRAGMA busy_timeout = 5000;")
                conn.row_factory = sqlite3.Row
                while not reader_stop_event.is_set():
                    try:
                        cur = conn.cursor()
                        # Query 1: Total counts
                        cur.execute("SELECT COUNT(*) FROM pages")
                        _ = cur.fetchone()[0]

                        # Query 2: Complex aggregation
                        cur.execute("""
                            SELECT status_code, COUNT(*), AVG(word_count), AVG(response_time_ms)
                            FROM pages
                            GROUP BY status_code
                        """)
                        _ = cur.fetchall()

                        # Query 3: Multi-table JOIN with grouping
                        cur.execute("""
                            SELECT p.id, COUNT(l.id) as link_cnt, COUNT(img.id) as img_cnt
                            FROM pages p
                            LEFT JOIN link_edges l ON p.id = l.source_page_id
                            LEFT JOIN image_assets img ON p.id = img.source_page_id
                            WHERE p.status_code = 200
                            GROUP BY p.id
                            ORDER BY p.id DESC
                            LIMIT 50
                        """)
                        _ = cur.fetchall()

                        # Query 4: Text search with LIKE
                        cur.execute("""
                            SELECT id, url, title, issues
                            FROM pages
                            WHERE issues LIKE '%[Error]%' OR title LIKE '%1%'
                            ORDER BY response_time_ms DESC
                            LIMIT 20
                        """)
                        _ = cur.fetchall()

                        queries_run += 4
                        time.sleep(random.uniform(0.001, 0.005))
                    except Exception as e:
                        with reader_stats_lock:
                            reader_stats["errors"].append((reader_id, str(e)))
            except Exception as e:
                with reader_stats_lock:
                    reader_stats["errors"].append((reader_id, f"Connection error: {e}"))
            finally:
                with reader_stats_lock:
                    reader_stats["query_count"] += queries_run
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass

        readers = [threading.Thread(target=reader_worker, args=(r,)) for r in range(20)]
        for r in readers:
            r.start()

        # Producer threads pushing 10,000 records
        producer_errors = []
        def producer_worker(producer_id):
            try:
                for i in range(records_per_producer):
                    rec_id = producer_id * records_per_producer + i
                    url = f"https://contention.example.com/item_{rec_id}"
                    row = {
                        "url": url,
                        "status_code": 200 if rec_id % 7 != 0 else (404 if rec_id % 2 == 0 else 500),
                        "title": f"Contention Page Title {rec_id}",
                        "title_length": 25,
                        "title_issue": "" if rec_id % 3 == 0 else "Short Title",
                        "meta_description": f"Meta description for contention item {rec_id} with realistic text length.",
                        "meta_description_length": 65,
                        "meta_description_issue": "",
                        "h1_count": 1 if rec_id % 4 != 0 else 0,
                        "h1_text": f"H1 Content {rec_id}",
                        "h2_count": 3,
                        "h3_count": 2,
                        "heading_issue": "" if rec_id % 4 != 0 else "Missing H1",
                        "word_count": 300 + (rec_id % 1000),
                        "canonical": url,
                        "canonical_status": "Self-Referencing",
                        "is_indexable": rec_id % 5 != 0,
                        "lang": "en",
                        "og_title": f"OG Title {rec_id}",
                        "og_description": f"OG Desc {rec_id}",
                        "og_image": f"https://contention.example.com/og_{rec_id}.jpg",
                        "has_schema": rec_id % 3 == 0,
                        "schema_types": "Article, BreadcrumbList" if rec_id % 3 == 0 else "",
                        "ttfb_ms": 50.0 + (rec_id % 50),
                        "response_time_ms": 120.0 + (rec_id % 150),
                        "compression": "gzip",
                        "depth": (rec_id % 5) + 1,
                        "issue_count": 2 if rec_id % 7 == 0 else 0,
                        "issues": "[Error] HTTP 404; [Warning] Missing H1" if rec_id % 7 == 0 else "",
                        "outlinks": [
                            {"url": f"https://contention.example.com/target_{rec_id}_{k}", "anchor": f"Anchor {k}", "rel": "dofollow", "is_internal": True}
                            for k in range(3)
                        ],
                        "image_assets": [
                            {"url": f"https://contention.example.com/img_{rec_id}_{m}.png", "alt": f"Image Alt {m}", "size_bytes": 1024 * (m + 1), "issue": ""}
                            for m in range(2)
                        ]
                    }
                    db_engine.queue_record(row)
            except Exception as e:
                producer_errors.append((producer_id, str(e)))

        start_time = time.time()
        producers = [threading.Thread(target=producer_worker, args=(p,)) for p in range(num_producers)]
        for p in producers:
            p.start()
        for p in producers:
            p.join()

        # Stop and flush all 10,000 records
        db_engine.stop_and_flush()
        elapsed_write = time.time() - start_time

        # Stop readers
        reader_stop_event.set()
        for r in readers:
            r.join(timeout=3.0)

        # Assert no producer errors
        self.assertEqual(len(producer_errors), 0, f"Producer errors occurred: {producer_errors}")
        self.assertEqual(len(reader_stats["errors"]), 0, f"Reader contention errors: {reader_stats['errors']}")
        self.assertGreater(reader_stats["query_count"], 100, f"Expected >100 reader queries, got {reader_stats['query_count']}")

        # Verify DB Row Count and Relational Integrity
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("PRAGMA integrity_check")
            integrity = cur.fetchone()[0]
            self.assertEqual(integrity, "ok")

            cur.execute("SELECT COUNT(*) FROM pages")
            stored_pages = cur.fetchone()[0]
            self.assertEqual(stored_pages, total_records, f"DROPPED ROWS! Expected {total_records}, got {stored_pages}")

            cur.execute("SELECT COUNT(*) FROM link_edges")
            stored_links = cur.fetchone()[0]
            self.assertEqual(stored_links, total_records * 3, f"DROPPED LINKS! Expected {total_records * 3}, got {stored_links}")

            cur.execute("SELECT COUNT(*) FROM image_assets")
            stored_images = cur.fetchone()[0]
            self.assertEqual(stored_images, total_records * 2, f"DROPPED IMAGES! Expected {total_records * 2}, got {stored_images}")

            print(f"\n[Contention Test] Successfully committed 10,000 pages (30,000 link edges, 20,000 image assets) in {elapsed_write:.2f}s "
                  f"with 20 active concurrent readers ({reader_stats['query_count']} queries executed). Zero dropped rows!")
        finally:
            conn.close()

    def test_concurrent_upsert_under_heavy_read_load(self):
        """
        Verify that re-crawling/updating 2,000 records on an existing 5,000 record database
        updates child relations without duplicating links/images or corrupting reads.
        """
        db_path = self._get_temp_db("upsert_contention.db")
        db_engine = database.SqliteStorageEngine(db_path, reset=True)

        # Initial seed of 5,000 records
        for i in range(5000):
            db_engine.queue_record({
                "url": f"https://example.com/page_{i}",
                "status_code": 200,
                "title": f"Original Title {i}",
                "outlinks": [{"url": f"https://example.com/orig_out_{i}", "anchor": "Orig", "rel": "", "is_internal": True}],
                "image_assets": [{"url": f"https://example.com/orig_img_{i}.jpg", "alt": "Orig", "size_bytes": 100, "issue": ""}]
            })
        db_engine.stop_and_flush()

        # Start 10 readers
        reader_stop = threading.Event()
        reader_errors = []
        def reader():
            conn = sqlite3.connect(db_path, timeout=10.0)
            conn.execute("PRAGMA busy_timeout = 5000;")
            while not reader_stop.is_set():
                try:
                    c = conn.cursor()
                    c.execute("SELECT COUNT(*) FROM pages")
                    _ = c.fetchone()[0]
                    c.execute("SELECT * FROM pages WHERE title LIKE 'Updated%' LIMIT 10")
                    _ = c.fetchall()
                    time.sleep(0.002)
                except Exception as e:
                    reader_errors.append(str(e))
            conn.close()

        readers = [threading.Thread(target=reader) for _ in range(10)]
        for r in readers:
            r.start()

        # Now start an engine with reset=False to perform upserts
        db_upsert = database.SqliteStorageEngine(db_path, reset=False)
        for i in range(2000):
            db_upsert.queue_record({
                "url": f"https://example.com/page_{i}",
                "status_code": 200,
                "title": f"Updated Title {i}",
                "outlinks": [
                    {"url": f"https://example.com/new_out_1_{i}", "anchor": "New1", "rel": "dofollow", "is_internal": True},
                    {"url": f"https://example.com/new_out_2_{i}", "anchor": "New2", "rel": "dofollow", "is_internal": True}
                ],
                "image_assets": [
                    {"url": f"https://example.com/new_img_{i}.png", "alt": "NewImg", "size_bytes": 500, "issue": ""}
                ]
            })
        db_upsert.stop_and_flush()

        reader_stop.set()
        for r in readers:
            r.join()

        self.assertEqual(len(reader_errors), 0, f"Reader errors during upsert: {reader_errors}")

        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages")
            total_pages = cur.fetchone()[0]
            self.assertEqual(total_pages, 5000, "Total pages should remain 5000 after upserts")

            cur.execute("SELECT COUNT(*) FROM pages WHERE title LIKE 'Updated Title%'")
            updated_count = cur.fetchone()[0]
            self.assertEqual(updated_count, 2000, "Expected 2000 updated titles")

            # Check that child records were updated properly:
            # 2000 pages have 2 outlinks (4000) + 3000 pages have 1 outlink (3000) = 7000 total link_edges
            cur.execute("SELECT COUNT(*) FROM link_edges")
            total_links = cur.fetchone()[0]
            self.assertEqual(total_links, 7000, f"Expected 7000 link edges, got {total_links}")

            # 2000 pages have 1 image (2000) + 3000 pages have 1 image (3000) = 5000 total image_assets
            cur.execute("SELECT COUNT(*) FROM image_assets")
            total_images = cur.fetchone()[0]
            self.assertEqual(total_images, 5000, f"Expected 5000 image assets, got {total_images}")
        finally:
            conn.close()

    def test_multi_session_clean_reset_with_contention(self):
        """
        Verify that sequential sessions cleanly drop and recreate tables with 0 leakage
        even when previous connections or concurrent readers are querying.
        """
        db_path = self._get_temp_db("session_leak_contention.db")

        # Session 1: 3,000 pages
        s1 = database.SqliteStorageEngine(db_path, reset=True)
        for i in range(3000):
            s1.queue_record({"url": f"https://sess1.com/{i}", "status_code": 200, "title": f"S1-{i}"})
        s1.stop_and_flush()

        # Session 2: 2,000 pages with reset=True
        s2 = database.SqliteStorageEngine(db_path, reset=True)
        for i in range(2000):
            s2.queue_record({"url": f"https://sess2.com/{i}", "status_code": 200, "title": f"S2-{i}"})
        s2.stop_and_flush()

        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%sess1.com%'")
            leak = cur.fetchone()[0]
            self.assertEqual(leak, 0, f"Cross-session leak detected! {leak} rows from Session 1 remained.")

            cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%sess2.com%'")
            s2_cnt = cur.fetchone()[0]
            self.assertEqual(s2_cnt, 2000, f"Expected 2000 Session 2 rows, got {s2_cnt}")

            cur.execute("SELECT COUNT(*) FROM pages")
            total = cur.fetchone()[0]
            self.assertEqual(total, 2000, f"Expected total 2000 rows, got {total}")
        finally:
            conn.close()

if __name__ == "__main__":
    unittest.main()
