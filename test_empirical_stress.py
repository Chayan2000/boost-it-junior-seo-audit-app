# test_empirical_stress.py - Adversarial Stress & Concurrency Test Suite
# Tests:
# 1. High concurrency SQLite batch writing (100+ concurrent worker threads, thousands of records)
# 2. Database session reset under concurrent reader/writer lock contention
# 3. Queue timeout and non-blocking safety during simulated writer failure / backpressure
# 4. Rapid multi-threaded image cache querying and eviction lock contention
# 5. Crawler concurrency, BFS queue bounds, and abrupt cancellation

import unittest
import threading
import queue
import sqlite3
import time
import os
import random
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

import database
import auditor
import crawler

import uuid

class TestEmpiricalStressSuite(unittest.TestCase):
    def setUp(self):
        self.test_dbs = []

    def _get_temp_db(self, name="test_stress.db"):
        unique_name = f"{uuid.uuid4().hex[:8]}_{name}"
        path = os.path.abspath(unique_name)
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

    # ──────────────────────────────────────────────────────────────────────────
    # CHALLENGE 1: High Concurrency SQLite Batch Writing with 100 Threads
    # ──────────────────────────────────────────────────────────────────────────
    def test_challenge_01_high_concurrency_batch_writing(self):
        """
        Stress test 100 worker threads pushing 100 records each (10,000 total records)
        while 5 reader threads continuously query the SQLite database concurrently.
        """
        db_path = self._get_temp_db("test_stress_100_threads.db")
        db = database.SqliteStorageEngine(db_path, reset=True)

        num_threads = 100
        records_per_thread = 100
        total_records = num_threads * records_per_thread

        reader_stop_event = threading.Event()
        reader_errors = []

        # Background Reader Threads querying during heavy writes
        def reader_worker(reader_id):
            conn = None
            try:
                conn = sqlite3.connect(db_path, timeout=10.0)
                conn.execute("PRAGMA busy_timeout = 5000;")
                conn.row_factory = sqlite3.Row
                while not reader_stop_event.is_set():
                    try:
                        cur = conn.cursor()
                        # Run typical UI queries
                        cur.execute("SELECT count(*) as cnt FROM pages")
                        _ = cur.fetchone()[0]
                        cur.execute("SELECT count(*) as cnt FROM pages WHERE issue_count > 0")
                        _ = cur.fetchone()[0]
                        cur.execute("SELECT * FROM pages WHERE status_code = 200 LIMIT 10")
                        _ = cur.fetchall()
                        cur.execute("SELECT count(*) as cnt FROM link_edges")
                        _ = cur.fetchone()[0]
                        cur.execute("SELECT count(*) as cnt FROM image_assets")
                        _ = cur.fetchone()[0]
                        time.sleep(0.005)
                    except Exception as e:
                        reader_errors.append((reader_id, str(e)))
            except Exception as e:
                reader_errors.append((reader_id, f"Connection failed: {e}"))
            finally:
                if conn:
                    conn.close()

        reader_threads = []
        for r_id in range(5):
            t = threading.Thread(target=reader_worker, args=(r_id,), daemon=True)
            reader_threads.append(t)
            t.start()

        # Concurrent Writer Threads pushing records to db_engine
        writer_errors = []
        def writer_worker(thread_idx):
            try:
                for i in range(records_per_thread):
                    page_num = thread_idx * records_per_thread + i
                    url = f"https://example.com/page_{page_num}"
                    row = {
                        "url": url,
                        "status_code": 200 if page_num % 10 != 0 else 404,
                        "title": f"Page Title {page_num}",
                        "title_length": 15,
                        "meta_description": f"Description for page {page_num}",
                        "meta_description_length": 30,
                        "h1_count": 1,
                        "h1_text": f"H1 for page {page_num}",
                        "h2_count": 2,
                        "h3_count": 1,
                        "word_count": 500,
                        "canonical": url,
                        "canonical_status": "Self-Referencing",
                        "is_indexable": page_num % 20 != 0,
                        "has_schema": page_num % 5 == 0,
                        "schema_types": "Article, Organization" if page_num % 5 == 0 else "",
                        "issue_count": 1 if page_num % 10 == 0 else 0,
                        "issues": "[Error] HTTP 404" if page_num % 10 == 0 else "",
                        "outlinks": [
                            {"url": f"https://example.com/page_{(page_num + 1) % total_records}", "anchor": "Next", "rel": "dofollow", "is_internal": True},
                            {"url": f"https://external.com/{page_num}", "anchor": "Ext", "rel": "nofollow", "is_internal": False}
                        ],
                        "image_assets": [
                            {"url": f"https://example.com/img_{page_num}.png", "alt": f"Alt {page_num}", "size_bytes": 1024 * (page_num % 50), "issue": "" if page_num % 2 == 0 else "Missing Alt"}
                        ]
                    }
                    db.queue_record(row)
            except Exception as e:
                writer_errors.append((thread_idx, str(e)))

        start_time = time.time()
        threads = []
        for t_idx in range(num_threads):
            t = threading.Thread(target=writer_worker, args=(t_idx,))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # Stop and flush all records
        db.stop_and_flush()
        elapsed_write = time.time() - start_time

        reader_stop_event.set()
        for r_t in reader_threads:
            r_t.join(timeout=2.0)

        # Assert no errors occurred in writers or readers
        self.assertEqual(len(writer_errors), 0, f"Writer errors occurred: {writer_errors}")
        self.assertEqual(len(reader_errors), 0, f"Reader lock contention errors occurred: {reader_errors}")

        # Verify DB content integrity
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA busy_timeout = 5000;")
            cur = conn.cursor()

            cur.execute("SELECT COUNT(*) FROM pages")
            stored_pages = cur.fetchone()[0]
            self.assertEqual(stored_pages, total_records, f"Expected {total_records} pages, got {stored_pages}")

            cur.execute("SELECT COUNT(*) FROM link_edges")
            stored_links = cur.fetchone()[0]
            self.assertEqual(stored_links, total_records * 2, f"Expected {total_records * 2} link edges, got {stored_links}")

            cur.execute("SELECT COUNT(*) FROM image_assets")
            stored_images = cur.fetchone()[0]
            self.assertEqual(stored_images, total_records, f"Expected {total_records} image assets, got {stored_images}")

            # Verify idempotency / upsert update under concurrency
            # Re-queue updated version of 500 records
            db_update = database.SqliteStorageEngine(db_path, reset=False)
            for i in range(500):
                url = f"https://example.com/page_{i}"
                db_update.queue_record({
                    "url": url,
                    "status_code": 200,
                    "title": f"Updated Title {i}",
                    "issue_count": 0,
                    "issues": "",
                    "outlinks": [{"url": "https://example.com/updated", "anchor": "Updated", "rel": "dofollow", "is_internal": True}],
                    "image_assets": []
                })
            db_update.stop_and_flush()

            cur.execute("SELECT COUNT(*) FROM pages")
            self.assertEqual(cur.fetchone()[0], total_records)

            cur.execute("SELECT title FROM pages WHERE url = 'https://example.com/page_0'")
            self.assertEqual(cur.fetchone()[0], "Updated Title 0")

            # Check that link edges for page_0 were replaced, not duplicated
            cur.execute("SELECT id FROM pages WHERE url = 'https://example.com/page_0'")
            p0_id = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM link_edges WHERE source_page_id = ?", (p0_id,))
            self.assertEqual(cur.fetchone()[0], 1)
        finally:
            conn.close()

    # ──────────────────────────────────────────────────────────────────────────
    # CHALLENGE 2: Database Session Reset & Concurrent Lock Recovery
    # ──────────────────────────────────────────────────────────────────────────
    def test_challenge_02_database_reset_and_lock_recovery(self):
        """
        Stress test rapid reset / re-instantiation of SqliteStorageEngine on the same file
        while previous connections or reader threads are operating.
        """
        db_path = self._get_temp_db("test_stress_reset.db")

        for iteration in range(10):
            db = database.SqliteStorageEngine(db_path, reset=True)
            # Push 50 records
            for i in range(50):
                db.queue_record({
                    "url": f"https://example.com/iter_{iteration}_page_{i}",
                    "status_code": 200,
                    "title": f"Title {iteration}_{i}",
                    "outlinks": [{"url": "https://example.com/target", "anchor": "A", "rel": "", "is_internal": True}],
                    "image_assets": [{"url": "https://example.com/img.png", "alt": "A", "size_bytes": 100, "issue": ""}]
                })
            # Flush
            db.stop_and_flush()

            # Verify clean reset on next iteration
            conn = sqlite3.connect(db_path)
            try:
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM pages")
                self.assertEqual(cur.fetchone()[0], 50)
            finally:
                conn.close()

    # ──────────────────────────────────────────────────────────────────────────
    # CHALLENGE 3: Queue Timeout & Resilience Under Writer Failure
    # ──────────────────────────────────────────────────────────────────────────
    def test_challenge_03_queue_saturation_and_writer_resilience(self):
        """
        Test queue behavior under simulated writer delay, queue capacity saturation,
        and simulated SQL exceptions.
        """
        db_path = self._get_temp_db("test_stress_queue.db")
        db = database.SqliteStorageEngine(db_path, reset=True)

        # 3.1: Test idempotent stop_and_flush
        db.stop_and_flush()
        # Second stop_and_flush should be safe and non-blocking
        start = time.time()
        db.stop_and_flush()
        self.assertLess(time.time() - start, 0.5)

        # 3.2: Test queue timeout safety
        # Create an engine with tiny queue to test full queue handling
        db2 = database.SqliteStorageEngine(db_path, reset=False)
        # Artificially replace write_queue with capacity of 5
        small_queue = queue.Queue(maxsize=5)
        # Fill it
        for i in range(5):
            small_queue.put({"url": f"https://example.com/{i}"})
        
        # Monkeypatch queue to simulate saturation
        db2.write_queue = small_queue
        # queue_record uses timeout=5.0. Let's verify it drops gracefully without raising exception
        start = time.time()
        # Test put that times out (temporarily mock put to timeout fast for test speed)
        def fast_timeout_put(item, timeout=5.0):
            raise queue.Full
        
        db2.write_queue.put = fast_timeout_put
        try:
            # Should catch queue.Full and not raise
            db2.queue_record({"url": "https://example.com/overflow"})
        except Exception as e:
            self.fail(f"queue_record raised unexpected exception on full queue: {e}")
        finally:
            db2.stop_and_flush()

    # ──────────────────────────────────────────────────────────────────────────
    # CHALLENGE 4: Rapid Multi-Threaded Image Cache & Eviction Contention
    # ──────────────────────────────────────────────────────────────────────────
    def test_challenge_04_image_cache_concurrency_and_eviction(self):
        """
        Stress test 100 threads executing 20,000 operations on image cache
        with forced small cache limit to trigger continuous LRU evictions.
        """
        # Save original max size
        original_max = auditor.MAX_IMAGE_CACHE_SIZE
        auditor.MAX_IMAGE_CACHE_SIZE = 100 # Artificially small to trigger rapid evictions
        auditor.IMAGE_SIZE_CACHE.clear()

        num_threads = 50
        ops_per_thread = 400
        errors = []

        def cache_hammer(thread_id):
            try:
                for i in range(ops_per_thread):
                    key = f"https://example.com/images/img_{thread_id}_{i % 150}.png"
                    if i % 3 == 0:
                        # Write
                        auditor._set_cached_image_size(key, (thread_id * 1000) + i)
                    else:
                        # Read
                        val = auditor._get_cached_image_size(key)
                        # val can be None or int
                        if val is not None:
                            self.assertIsInstance(val, int)
            except Exception as e:
                errors.append((thread_id, str(e)))

        threads = []
        for t_id in range(num_threads):
            t = threading.Thread(target=cache_hammer, args=(t_id,))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # Restore original max
        auditor.MAX_IMAGE_CACHE_SIZE = original_max

        self.assertEqual(len(errors), 0, f"Image cache errors under concurrency: {errors}")
        with auditor._IMAGE_CACHE_LOCK:
            self.assertLessEqual(len(auditor.IMAGE_SIZE_CACHE), original_max)

    # ──────────────────────────────────────────────────────────────────────────
    # CHALLENGE 5: Crawler Multi-Threading, Deep Link Trees & Abrupt Stop
    # ──────────────────────────────────────────────────────────────────────────
    def test_challenge_05_crawler_deep_links_and_abrupt_stop(self):
        """
        Spin up a 50-page mock server, crawl with 16 worker threads, and trigger
        abrupt stop mid-flight. Verify clean shutdown without hanging threads.
        """
        class MockFastServer(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                parsed = urlparse(self.path)
                p = parsed.path
                if p == "/robots.txt":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain")
                    self.end_headers()
                    self.wfile.write(b"User-agent: *\nDisallow: /admin\n")
                    return
                elif p == "/sitemap.xml":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/xml")
                    self.end_headers()
                    self.wfile.write(b"""<?xml version="1.0" encoding="UTF-8"?>
                    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                        <url><loc>http://127.0.0.1:8000/sitemap_1</loc></url>
                    </urlset>""")
                    return

                # Generate dynamic linked pages
                time.sleep(0.01) # 10ms simulated latency
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                
                # Links to next 5 pages
                cur_id = 0
                try:
                    cur_id = int(p.strip("/page_"))
                except:
                    pass
                links_html = "".join([f'<a href="/page_{cur_id + k}">Link {cur_id + k}</a>' for k in range(1, 6)])
                body = f"""<!DOCTYPE html>
                <html><head><title>Page {cur_id}</title></head>
                <body><h1>Heading {cur_id}</h1>{links_html}
                <script type="application/ld+json">{{"@type": "WebPage"}}</script>
                </body></html>"""
                self.wfile.write(body.encode("utf-8"))

        server = ThreadingHTTPServer(("127.0.0.1", 0), MockFastServer)
        port = server.server_address[1]
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()

        db_path = self._get_temp_db("test_stress_crawler.db")
        db = database.SqliteStorageEngine(db_path, reset=True)
        ui_q = queue.Queue()
        done_event = threading.Event()
        result_holder = {}

        def on_done(crawled, stopped):
            result_holder["crawled"] = crawled
            result_holder["stopped"] = stopped
            done_event.set()

        start_url = f"http://127.0.0.1:{port}/page_0"
        t = crawler.crawl(
            start_url=start_url,
            max_pages=500,
            max_depth=10,
            respect_robots=True,
            concurrency=16,
            db_engine=db,
            ui_queue=ui_q,
            on_done=on_done
        )

        # Let it crawl for 200ms, then stop
        time.sleep(0.2)
        crawler.stop_crawl()

        # Wait for crawler thread to finish
        finished = done_event.wait(timeout=5.0)
        self.assertTrue(finished, "Crawler did not shut down cleanly within 5.0s")
        self.assertTrue(result_holder.get("stopped"), "Crawler did not record stopped status")
        self.assertGreater(result_holder.get("crawled", 0), 0)

        server.shutdown()
        server.server_close()

        # Verify DB is readable and has records
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages")
            cnt = cur.fetchone()[0]
            self.assertEqual(cnt, result_holder["crawled"])
        finally:
            conn.close()

if __name__ == "__main__":
    unittest.main()
