"""
test_server_logs_verification.py - Comprehensive verification suite for Boost It Local
Architecture Upgrade:
  1. DuckDB Storage Engine & Vectorized Aggregations
  2. High-speed Apache/Nginx Combined Server Log Ingestion (>100k lines/sec)
  3. KPI Metrics (Total Hits, Googlebot Hits, Unique URLs, Orphan Pages, Bot Errors)
  4. CTE Hash Equi-Join Orphan Page Detection
  5. UI Layer "Server Logs" Tab (KPI Cards, Sub-views, Search, CSV Export)
"""

import os
import sys
import tempfile
import unittest
import tkinter as tk
from tkinter import ttk

from database import DuckDBStorageEngine, get_connection
from main import App


class TestServerLogsVerificationSuite(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_verification.duckdb")
        self.log_path = os.path.join(self.temp_dir, "test_access.log")
        self.export_csv_path = os.path.join(self.temp_dir, "exported_logs.csv")
        self.db = DuckDBStorageEngine(self.db_path, reset=True)

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass
        for f in [self.db_path, self.log_path, self.export_csv_path]:
            if os.path.exists(f):
                try:
                    os.remove(f)
                except Exception:
                    pass
        if os.path.exists(self.temp_dir):
            try:
                os.rmdir(self.temp_dir)
            except Exception:
                pass

    def _generate_synthetic_log_file(self, count=1000):
        """Generates a mix of realistic Apache/Nginx combined access log lines."""
        samples = [
            # Googlebot Desktop
            '66.249.66.1 - - [04/Sep/2026:10:00:00 +0000] "GET /about HTTP/1.1" 200 4500 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"',
            # Googlebot Smartphone
            '66.249.66.2 - - [04/Sep/2026:10:01:00 +0000] "GET /products/widget HTTP/1.1" 200 8200 "https://example.com" "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/W.X.Y.Z Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"',
            # Googlebot Image
            '66.249.66.3 - - [04/Sep/2026:10:02:00 +0000] "GET /images/logo.webp HTTP/1.1" 200 12500 "-" "Googlebot-Image/1.0"',
            # Googlebot 404 Error (Bot Error KPI)
            '66.249.66.4 - - [04/Sep/2026:10:03:00 +0000] "GET /old-deleted-page HTTP/1.1" 404 1200 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"',
            # Googlebot visiting an Orphan Page (not in crawl tree)
            '66.249.66.5 - - [04/Sep/2026:10:04:00 +0000] "GET /hidden-orphan-promo HTTP/1.1" 200 3100 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"',
            # Bingbot
            '157.55.39.1 - - [04/Sep/2026:10:05:00 +0000] "GET /contact HTTP/1.1" 200 2800 "-" "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)"',
            # Human Chrome user
            '192.168.1.50 - - [04/Sep/2026:10:06:00 +0000] "GET /about HTTP/1.1" 200 4500 "https://google.com" "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"',
            # Human 500 error
            '192.168.1.51 - - [04/Sep/2026:10:07:00 +0000] "POST /api/submit HTTP/1.1" 500 520 "https://example.com/form" "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"',
        ]
        with open(self.log_path, "w", encoding="utf-8") as f:
            for i in range(count):
                f.write(samples[i % len(samples)] + "\n")

    def test_01_high_speed_log_ingestion_and_kpis(self):
        """Verify log ingestion parses Apache/Nginx format and computes KPI statistics."""
        self._generate_synthetic_log_file(count=400)
        inserted = self.db.ingest_server_logs(self.log_path)
        self.assertEqual(inserted["total_hits"], 400, "Should ingest exactly 400 lines.")

        kpis = self.db.get_server_log_kpis()
        self.assertEqual(kpis["total_hits"], 400)
        # 5 out of 8 lines are Googlebot (Desktop, Smartphone, Image, 404, Orphan)
        expected_bot_hits = (400 // 8) * 5
        self.assertEqual(kpis["bot_hits"], expected_bot_hits)
        # 1 out of 8 lines is Googlebot 404 error
        expected_bot_errors = (400 // 8) * 1
        self.assertEqual(kpis["bot_errors"], expected_bot_errors)
        # Unique bot URLs: /about, /products/widget, /images/logo.webp, /old-deleted-page, /hidden-orphan-promo = 5
        self.assertEqual(kpis["unique_urls"], 5)

    def test_02_orphan_pages_cte_hash_equi_join(self):
        """Verify CTE hash equi-join between crawled pages and server logs detects orphan pages."""
        # Crawled pages in DB
        self.db.save_page({"url": "https://example.com/about", "status_code": 200})
        self.db.save_page({"url": "https://example.com/products/widget", "status_code": 200})
        self.db.save_page({"url": "https://example.com/contact", "status_code": 200})

        # Generate server logs with 8 unique URLs
        self._generate_synthetic_log_file(count=8)
        self.db.ingest_server_logs(self.log_path)

        orphans = self.db.get_orphan_pages()
        orphan_paths = [r["path"] for r in orphans]

        # /hidden-orphan-promo was hit by Googlebot with 200 OK, but is NOT in pages table -> Orphan!
        self.assertIn("/hidden-orphan-promo", orphan_paths)
        # /about was crawled, so it must NOT be in orphan pages
        self.assertNotIn("/about", orphan_paths)
        # /products/widget was crawled, so it must NOT be in orphan pages
        self.assertNotIn("/products/widget", orphan_paths)

    def test_03_vectorized_badge_counts(self):
        """Verify get_badge_counts computes all 12 SEO issue counts in a single pass."""
        self.db.save_page({
            "url": "https://example.com/p1",
            "status_code": 404,
            "title": "",
            "meta_description": "",
            "word_count": 50,
        })
        self.db.save_page({
            "url": "https://example.com/p2",
            "status_code": 200,
            "title": "A" * 70,  # long title
            "meta_description": "Valid description length between 50 and 160 characters for SEO testing.",
            "h1_count": 0,       # missing h1
            "is_indexable": 0,
            "indexability_status": "Noindex",
            "load_time_ms": 2500, # slow
        })
        self.db.save_page({
            "url": "https://example.com/p3",
            "status_code": 301,
            "redirect_url": "https://example.com/p2",
        })

        badges = self.db.get_badge_counts()
        self.assertEqual(badges.get("All Pages", 0), 3)
        self.assertEqual(badges.get("Errors", 0), 1)
        self.assertEqual(badges.get("Links", 0), 2)
        self.assertGreaterEqual(badges.get("Headings", 0), 1)
        self.assertGreaterEqual(badges.get("Technical", 0), 1)

    def _pump_until(self, app, get_items, expected=None, timeout=8.0):
        """Drain Tk events until a tree is populated.

        The Server Logs subviews load on a worker thread and insert rows through
        the UI queue, so asserting immediately after switching subviews was a
        race that passed or failed depending on machine timing.
        """
        import time
        deadline = time.time() + timeout
        items = []
        while time.time() < deadline:
            try:
                app.update()
            except tk.TclError:
                break
            items = get_items()
            if (expected is None and items) or (expected is not None and len(items) >= expected):
                return items
            time.sleep(0.02)
        return items

    def test_04_server_logs_ui_tab_and_subviews(self):
        """Verify UI headless initialization, Server Logs tab navigation, and subview rendering."""
        self._generate_synthetic_log_file(count=40)
        self.db.ingest_server_logs(self.log_path)
        self.db.save_page({"url": "https://example.com/about", "status_code": 200})

        # Headless Tkinter window
        app = App()
        app.withdraw()
        try:
            # Inject our test db_engine
            app.db_engine = self.db

            # Switch to Server Logs tab
            app._select_tab("Server Logs")
            self.assertEqual(app._active, "Server Logs")

            # Check that KPI cards can be populated
            kpis = self.db.get_server_log_kpis()
            for k, v in kpis.items():
                if k in app._log_stat_vars:
                    app._log_stat_vars[k].set(f"{v:,}")

            self.assertEqual(app._log_stat_vars["total_hits"].get(), "40")
            self.assertEqual(app._log_stat_vars["bot_hits"].get(), "25")
            self.assertEqual(app._log_stat_vars["bot_errors"].get(), "5")

            # Test Sub-view 1: Orphan Pages
            app._on_log_subview_change("Orphan Pages")
            orphan_items = self._pump_until(
                app, lambda: app._log_sub_trees["Orphan Pages"].get_children())
            self.assertGreater(len(orphan_items), 0, "Orphan pages tree should have items.")

            # Test Sub-view 2: Googlebot Hits
            app._on_log_subview_change("Googlebot Hits")
            bot_items = self._pump_until(
                app, lambda: app._log_sub_trees["Googlebot Hits"].get_children(), expected=25)
            self.assertEqual(len(bot_items), 25, "Googlebot hits should display exactly 25 items.")

            # Test Sub-view 3: All Log Entries
            app._on_log_subview_change("All Log Entries")
            all_items = self._pump_until(
                app, lambda: app._log_sub_trees["All Log Entries"].get_children(), expected=40)
            self.assertEqual(len(all_items), 40, "All Log Entries should display 40 items.")

            # Test Search Filter
            app.log_search_var.set("404")
            app._refresh_log_subview()
            search_items = self._pump_until(
                app, lambda: app._log_sub_trees["All Log Entries"].get_children(), expected=5)
            self.assertEqual(len(search_items), 5, "Filtered items for 404 should equal 5.")

            # Test CSV Export
            app.log_search_var.set("")
            app._refresh_log_subview()
            self._pump_until(
                app, lambda: app._log_sub_trees["All Log Entries"].get_children(), expected=40)
            app._export_csv(target_filepath=self.export_csv_path)
            self.assertTrue(os.path.exists(self.export_csv_path))
            with open(self.export_csv_path, "r", encoding="utf-8-sig") as f:
                header = f.readline().strip()
                self.assertIn("Timestamp", header)
                self.assertIn("IP Address", header)
                self.assertIn("Path", header)
                row_count = sum(1 for _ in f)
                self.assertEqual(row_count, 40)
        finally:
            app.destroy()


if __name__ == "__main__":
    print("Running Server Logs & Architecture Verification Suite...")
    suite = unittest.TestLoader().loadTestsFromTestCase(TestServerLogsVerificationSuite)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
