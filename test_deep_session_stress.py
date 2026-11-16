# test_deep_session_stress.py
# Deep empirical challenger stress test for Milestone 1 Iteration 2:
# 1. 20,000 records burst with complex graph (links + images) across 200 threads -> 0 dropped.
# 2. Multi-session sequential lifecycle (Session 1: 10k recs, Session 2: 10k recs, Session 3: 5k recs) -> 0 cross-session leakage.
# 3. Concurrent multi-session restart simulation (rapid crawl restart in main.py pattern).
# 4. Multi-threaded concurrent stop_and_flush() idempotency.
# 5. Adversarial payloads (SQL injection characters, emojis, null bytes, huge text, missing keys).

import unittest
import threading
import queue
import sqlite3
import time
import os
import random

import database
import auditor
import crawler

class TestDeepEmpiricalChallenger(unittest.TestCase):
    def setUp(self):
        self.test_dbs = []

    def _get_temp_db(self, name):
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

    def test_01_mega_burst_zero_drop(self):
        """
        Produce 20,000 records from 200 threads with 5 outlinks and 3 images each (100,000 links, 60,000 images).
        Verify that 100% of records are stored and 0 are dropped.
        """
        db_path = self._get_temp_db("mega_burst_test.db")
        db = database.SqliteStorageEngine(db_path)

        num_threads = 200
        records_per_thread = 100
        total_records = num_threads * records_per_thread # 20,000 records

        errors = []

        def worker(thread_id):
            try:
                for i in range(records_per_thread):
                    page_idx = thread_id * records_per_thread + i
                    url = f"https://example.com/burst_{page_idx}"
                    row = {
                        "url": url,
                        "status_code": 200,
                        "title": f"Burst Title {page_idx}",
                        "meta_description": f"Meta description for burst {page_idx}",
                        "h1_text": f"H1 {page_idx}",
                        "word_count": 250,
                        "canonical": url,
                        "is_indexable": True,
                        "outlinks": [
                            {"url": f"https://example.com/target_{page_idx}_{k}", "anchor": f"A{k}", "rel": "dofollow", "is_internal": True}
                            for k in range(5)
                        ],
                        "image_assets": [
                            {"url": f"https://example.com/img_{page_idx}_{m}.jpg", "alt": f"Alt {m}", "size_bytes": 5000, "issue": ""}
                            for m in range(3)
                        ]
                    }
                    db.queue_record(row)
            except Exception as e:
                errors.append((thread_id, str(e)))

        threads = [threading.Thread(target=worker, args=(t,)) for t in range(num_threads)]
        t0 = time.time()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        # Stop and flush
        db.stop_and_flush()
        duration = time.time() - t0

        self.assertEqual(len(errors), 0, f"Worker errors: {errors}")

        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages")
            page_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM link_edges")
            link_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM image_assets")
            image_count = cur.fetchone()[0]

            self.assertEqual(page_count, total_records, f"Dropped pages! Expected {total_records}, got {page_count}")
            self.assertEqual(link_count, total_records * 5, f"Expected {total_records * 5} links, got {link_count}")
            self.assertEqual(image_count, total_records * 3, f"Expected {total_records * 3} images, got {image_count}")
            print(f"\n[Test 1] Mega burst 20,000 records (100k links, 60k images) committed in {duration:.2f}s (Throughput: {total_records/duration:.1f} rec/s).")
        finally:
            conn.close()

    def test_02_multi_session_cross_session_leak_isolation(self):
        """
        Run 3 consecutive crawl sessions on the SAME db file:
        - Session 1: 10,000 records (prefix: sess1_)
        - Session 2: 10,000 records (prefix: sess2_)
        - Session 3: 5,000 records (prefix: sess3_)
        Verify that in Session 3, exactly 5,000 records exist and ZERO records from sess1_ or sess2_ leak!
        """
        db_path = self._get_temp_db("multi_session_isolation.db")

        # Session 1
        db1 = database.SqliteStorageEngine(db_path, reset=True)
        for i in range(10000):
            db1.queue_record({
                "url": f"https://example.com/sess1_{i}",
                "status_code": 200,
                "title": f"Session 1 Title {i}",
                "outlinks": [{"url": "https://example.com/sess1_out", "anchor": "A", "rel": "", "is_internal": True}],
                "image_assets": [{"url": "https://example.com/sess1_img.png", "alt": "A", "size_bytes": 100, "issue": ""}]
            })
        db1.stop_and_flush()

        # Session 2
        db2 = database.SqliteStorageEngine(db_path, reset=True)
        for i in range(10000):
            db2.queue_record({
                "url": f"https://example.com/sess2_{i}",
                "status_code": 200,
                "title": f"Session 2 Title {i}",
                "outlinks": [{"url": "https://example.com/sess2_out", "anchor": "A", "rel": "", "is_internal": True}],
                "image_assets": [{"url": "https://example.com/sess2_img.png", "alt": "A", "size_bytes": 100, "issue": ""}]
            })
        db2.stop_and_flush()

        # Session 3
        db3 = database.SqliteStorageEngine(db_path, reset=True)
        for i in range(5000):
            db3.queue_record({
                "url": f"https://example.com/sess3_{i}",
                "status_code": 200,
                "title": f"Session 3 Title {i}",
                "outlinks": [{"url": "https://example.com/sess3_out", "anchor": "A", "rel": "", "is_internal": True}],
                "image_assets": [{"url": "https://example.com/sess3_img.png", "alt": "A", "size_bytes": 100, "issue": ""}]
            })
        db3.stop_and_flush()

        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%sess1_%'")
            leak_sess1 = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%sess2_%'")
            leak_sess2 = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM pages WHERE url LIKE '%sess3_%'")
            sess3_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM pages")
            total = cur.fetchone()[0]

            self.assertEqual(leak_sess1, 0, f"Session 1 records leaked: {leak_sess1}")
            self.assertEqual(leak_sess2, 0, f"Session 2 records leaked: {leak_sess2}")
            self.assertEqual(sess3_count, 5000, f"Expected 5,000 session 3 records, got {sess3_count}")
            self.assertEqual(total, 5000, f"Expected total 5,000 records, got {total}")
            print(f"\n[Test 2] Multi-session cross-session isolation PASSED with 0 leakage across 25,000 total lifecycle records.")
        finally:
            conn.close()

    def test_03_rapid_start_stop_restart_race_condition(self):
        """
        Simulate rapid GUI crawl restart pattern:
        Crawl 1 starts pushing records in background threads -> user clicks Stop -> immediately clicks Start (Crawl 2).
        Ensure no deadlock, no crash, and Crawl 2 completely dominates the database cleanly.
        """
        db_path = self._get_temp_db("rapid_restart_race.db")

        engine = None
        for cycle in range(5):
            if engine is not None:
                engine.stop_and_flush()

            engine = database.SqliteStorageEngine(db_path, reset=True)
            
            # Fire 10 background writer threads pushing records
            stop_producer = threading.Event()
            def background_producer(cid, eng):
                i = 0
                while not stop_producer.is_set() and i < 500:
                    eng.queue_record({
                        "url": f"https://example.com/cycle_{cid}_{threading.get_ident()}_{i}",
                        "status_code": 200,
                        "title": f"Cycle {cid} item {i}",
                        "outlinks": [],
                        "image_assets": []
                    })
                    i += 1
                    time.sleep(0.001)

            producer_threads = [threading.Thread(target=background_producer, args=(cycle, engine)) for _ in range(10)]
            for pt in producer_threads:
                pt.start()

            # Let it run briefly
            time.sleep(0.05)
            # Stop producers
            stop_producer.set()
            for pt in producer_threads:
                pt.join()

        if engine is not None:
            engine.stop_and_flush()

        # Check DB consistency
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("PRAGMA integrity_check")
            integrity = cur.fetchone()[0]
            self.assertEqual(integrity, "ok")
            cur.execute("SELECT COUNT(*) FROM pages")
            final_count = cur.fetchone()[0]
            self.assertGreater(final_count, 0)
            print(f"\n[Test 3] Rapid start/stop/restart race test PASSED with SQLite integrity = ok (Final cycle records: {final_count}).")
        finally:
            conn.close()

    def test_04_concurrent_stop_and_flush_idempotency(self):
        """
        Call stop_and_flush() from 20 threads simultaneously on the same engine.
        Verify that no deadlock, no exception, and writer terminates cleanly.
        """
        db_path = self._get_temp_db("concurrent_stop_flush.db")
        db = database.SqliteStorageEngine(db_path)

        for i in range(1000):
            db.queue_record({
                "url": f"https://example.com/item_{i}",
                "status_code": 200,
                "title": f"Title {i}"
            })

        errors = []
        def flusher(tid):
            try:
                db.stop_and_flush()
            except Exception as e:
                errors.append((tid, str(e)))

        threads = [threading.Thread(target=flusher, args=(t,)) for t in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(errors), 0, f"Errors during concurrent stop_and_flush(): {errors}")
        self.assertFalse(db.writer_thread.is_alive())

        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages")
            self.assertEqual(cur.fetchone()[0], 1000)
            print(f"\n[Test 4] Concurrent stop_and_flush() idempotency test PASSED.")
        finally:
            conn.close()

    def test_05_adversarial_payloads_and_corrupt_data(self):
        """
        Inject SQL injection strings, emojis, long strings (100KB), None values, null bytes,
        missing keys, and invalid types into queue_record(). Verify no database crash or writer death.
        """
        db_path = self._get_temp_db("adversarial_payloads.db")
        db = database.SqliteStorageEngine(db_path)

        adversarial_rows = [
            # SQL Injection attempt in URL and Title
            {
                "url": "https://example.com/page?id=1'; DROP TABLE pages; --",
                "status_code": 200,
                "title": "'); DROP TABLE pages; --",
                "meta_description": "Normal desc",
                "outlinks": [{"url": "https://example.com/'; DROP TABLE link_edges; --", "anchor": "Inject", "rel": "", "is_internal": True}],
                "image_assets": [{"url": "https://example.com/img.jpg'; DROP TABLE image_assets; --", "alt": "Inject", "size_bytes": 100, "issue": ""}]
            },
            # Unicode and Emojis
            {
                "url": "https://example.com/emoji_🚀_🌟_🔥",
                "status_code": 200,
                "title": "Title with emojis 🎉 🚀 🌟 🔥 💥",
                "meta_description": "Chinese 中文 日本語 한국어 العربية",
                "h1_text": "Special symbols: £ € ¥ © ® ™ ± ≠ ≤ ≥",
                "outlinks": [{"url": "https://example.com/link_⚡", "anchor": "⚡ Anchor", "rel": "dofollow", "is_internal": True}],
                "image_assets": [{"url": "https://example.com/🖼️.png", "alt": "🖼️ Image", "size_bytes": 2048, "issue": ""}]
            },
            # Huge content strings
            {
                "url": "https://example.com/huge_text",
                "status_code": 200,
                "title": "A" * 10000,
                "meta_description": "B" * 50000,
                "h1_text": "C" * 10000,
                "issues": "Issue; " * 1000,
                "outlinks": [{"url": f"https://example.com/huge_{k}", "anchor": "X"*500, "rel": "dofollow", "is_internal": True} for k in range(50)],
                "image_assets": [{"url": f"https://example.com/huge_img_{k}.png", "alt": "Y"*500, "size_bytes": 999999999, "issue": ""} for k in range(30)]
            },
            # Missing or None keys
            {
                "url": "https://example.com/missing_keys",
                "status_code": None,
                "title": None,
                "meta_description": None,
                "h1_text": None,
                "ttfb_ms": None,
                "response_time_ms": None,
                "is_indexable": None,
                "has_schema": None,
                "outlinks": None,
                "image_assets": None
            },
            # Malformed outlink and image dicts with None/empty attributes
            {
                "url": "https://example.com/malformed_children",
                "status_code": 200,
                "outlinks": [{"corrupt_key": 123}, {}, {"url": None, "anchor": None}],
                "image_assets": [{"corrupt_key": 456}, {}, {"url": None, "alt": None, "size_bytes": 0}]
            }
        ]

        for row in adversarial_rows:
            db.queue_record(row)

        db.stop_and_flush()

        # Verify DB survived and is fully functional
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("PRAGMA integrity_check")
            self.assertEqual(cur.fetchone()[0], "ok")
            cur.execute("SELECT COUNT(*) FROM pages")
            count = cur.fetchone()[0]
            self.assertEqual(count, len(adversarial_rows))
            print(f"\n[Test 5] Adversarial payloads test PASSED. Stored {count}/{len(adversarial_rows)} records without error.")
        finally:
            conn.close()

if __name__ == "__main__":
    unittest.main()
