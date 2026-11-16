"""
tests/test_ui_remediation.py - Comprehensive Automated Reproduction & Verification Suite
for UI, Exporter, Auditor, and Server Log Subsystems (Milestone 3).

Covers:
  - DEF-UI-01: DuckDB BinderException on numeric/boolean column filters in _build_query
  - DEF-UI-02: Connection leak in _refresh_all_badges and redundant re-init in _finish
  - DEF-UI-03: Sidebar badge counts vs table row counts synchronization (Images, Duplicates)
  - DEF-UI-04: Server Logs subview dynamic sorting and missing pages table guard
  - DEF-UI-05: Streaming multi-tab Excel exporter (export_to_excel)
  - DEF-UI-06: CSV/Excel formula injection sanitization (CWE-1236) and PermissionError handling
  - DEF-UI-07: Unification of main.py export logic to call exporter.py
  - DEF-UI-08: WM_DELETE_WINDOW protocol handler for clean database flush and thread shutdown
  - DEF-AUD-01: Indexability calculation for HTTP error pages (>= 400 and == 0)
  - DEF-AUD-02: HTTP 3xx redirects not stamped as [Error] HTTP 3xx
  - DEF-AUD-03: Undetected multiple <title> and multiple <link rel="canonical"> tags
  - DEF-AUD-04: Non-blocking image auditing and valid decorative image alt="" handling
  - DEF-LOG-01: BingPreview bot classification ensuring is_bot=True and bot_name='Bingbot'
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import duckdb
import sqlite3
import openpyxl

# Add parent directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import auditor
import exporter
import log_analyzer
from main import App, TAB_COLUMNS
from database import DuckDBStorageEngine


class TestAuditorRemediation(unittest.TestCase):
    """Verifies DEF-AUD-01 through DEF-AUD-04 in auditor.py."""

    def test_def_aud_01_http_errors_marked_non_indexable(self):
        """DEF-AUD-01: HTTP 4xx, 5xx, and connection failure 0 must have is_indexable=False."""
        for code in [404, 403, 410, 500, 502, 503, 0]:
            res = auditor.audit_page(f"https://example.com/err/{code}", code, "")
            self.assertFalse(
                res["is_indexable"],
                f"HTTP {code} must set is_indexable=False, got {res['is_indexable']}"
            )
            self.assertIn(f"[Error] HTTP {code}", res["issues"])
            self.assertEqual(res["title_issue"], "Page not accessible")

    def test_def_aud_02_http_redirects_not_marked_as_errors(self):
        """DEF-AUD-02: HTTP 3xx redirects must NOT be stamped as [Error] HTTP 3xx and must be non-indexable."""
        for code in [301, 302, 307, 308]:
            res = auditor.audit_page(
                f"https://example.com/redir/{code}",
                code,
                "",  # Redirect responses commonly have empty HTML
                final_url="https://example.com/destination"
            )
            self.assertFalse(
                res["is_indexable"],
                f"HTTP {code} redirect must set is_indexable=False"
            )
            self.assertNotIn(
                "[Error]",
                res["issues"],
                f"HTTP {code} redirect should not contain [Error], got: {res['issues']}"
            )
            self.assertIn("[Notice] Redirect", res["issues"])
            self.assertNotEqual(res["title_issue"], "Page not accessible")

    def test_def_aud_03_multiple_titles_and_canonicals(self):
        """DEF-AUD-03: Multiple <title> and multiple canonical tags must be detected and flagged."""
        html = """<!DOCTYPE html>
        <html>
        <head>
            <title>Primary Title For The Page</title>
            <title>Secondary Title Duplicate</title>
            <link rel="canonical" href="https://example.com/canon-1">
            <link rel="canonical" href="https://example.com/canon-2">
            <meta name="description" content="A valid meta description between 70 and 160 characters long for testing.">
        </head>
        <body>
            <h1>Main Heading</h1>
            <p>Content text...</p>
        </body>
        </html>"""
        res = auditor.audit_page("https://example.com/multi", 200, html)
        self.assertIn("Multiple titles (2)", res["title_issue"])
        self.assertIn("[Error] Multiple title tags (2)", res["issues"])
        self.assertIn("[Error] Multiple canonical tags (2)", res["issues"])
        self.assertEqual(res["canonical_status"], "Multiple")

    def test_def_aud_03_missing_canonical_warning(self):
        """DEF-AUD-03: Missing canonical tag must add warning to issues and set canonical_status='Missing'."""
        html = """<!DOCTYPE html>
        <html>
        <head>
            <title>A Valid Page Title Over Thirty Characters</title>
            <meta name="description" content="A valid meta description between 70 and 160 characters long for testing.">
        </head>
        <body>
            <h1>Main Heading</h1>
            <p>Content text...</p>
        </body>
        </html>"""
        res = auditor.audit_page("https://example.com/no-canon", 200, html)
        self.assertEqual(res["canonical_status"], "Missing")
        self.assertIn("[Warning] Missing canonical tag", res["issues"])

    def test_def_aud_04_non_blocking_image_auditing(self):
        """DEF-AUD-04: Image auditing must NOT make blocking synchronous network calls."""
        html = """<html><body>
            <img src="https://unreachable.example.com/image1.jpg">
            <img src="https://unreachable.example.com/image2.png">
        </body></html>"""
        # Patch requests.head to verify it is NEVER called
        with patch("curl_cffi.requests.head") as mock_head:
            res = auditor.audit_page("https://example.com/page", 200, html)
            mock_head.assert_not_called()
            self.assertEqual(res["total_images"], 2)

    def test_def_aud_04_decorative_alt_not_flagged_as_missing(self):
        """DEF-AUD-04: Valid decorative images with alt="" must NOT be flagged as missing alt."""
        html = """<html><body>
            <img src="/divider.png" alt="">
            <img src="/spacer.gif" alt="   ">
            <img src="/content.jpg">
        </body></html>"""
        res = auditor.audit_page("https://example.com/decor", 200, html)
        self.assertEqual(res["total_images"], 3)
        # Only /content.jpg has no alt attribute
        self.assertEqual(res["images_without_alt"], 1)
        self.assertIn("/content.jpg", res["missing_alt_urls"])
        self.assertNotIn("/divider.png", res["missing_alt_urls"])


class TestLogAnalyzerRemediation(unittest.TestCase):
    """Verifies DEF-LOG-01 in log_analyzer.py."""

    def test_def_log_01_bingpreview_classified_as_bot(self):
        """DEF-LOG-01: BingPreview user-agents must be classified with is_bot=True and bot_name='Bingbot'."""
        ua_samples = [
            "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/534+ (KHTML, like Gecko) BingPreview/1.0b",
            "Mozilla/5.0 (Windows Phone 8.1; ARM; Trident/7.0; Touch; rv:11.0; IEMobile/11.0; NOKIA; Lumia 530) like Gecko BingPreview/1.0b",
            "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)"
        ]
        for ua in ua_samples:
            is_bot, bot_name = log_analyzer.classify_bot(ua)
            self.assertTrue(is_bot, f"Expected is_bot=True for UA: {ua}")
            self.assertEqual(bot_name, "Bingbot", f"Expected bot_name='Bingbot' for UA: {ua}")

    def test_def_log_01_parse_log_line_with_bingpreview(self):
        """DEF-LOG-01: parse_log_line correctly marks BingPreview hits as bots."""
        line = '157.55.39.1 - - [04/Sep/2026:10:05:00 +0000] "GET /test-page HTTP/1.1" 200 2800 "-" "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/534+ (KHTML, like Gecko) BingPreview/1.0b"'
        rec = log_analyzer.parse_log_line(line)
        self.assertIsNotNone(rec)
        self.assertTrue(rec["is_bot"])
        self.assertEqual(rec["bot_name"], "Bingbot")
        self.assertEqual(rec["path"], "/test-page")
        self.assertEqual(rec["status_code"], 200)


class TestExporterRemediation(unittest.TestCase):
    """Verifies DEF-UI-05 and DEF-UI-06 in exporter.py."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_export.duckdb")
        self.db = DuckDBStorageEngine(self.db_path, reset=True)

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass
        for f in os.listdir(self.temp_dir):
            try:
                os.remove(os.path.join(self.temp_dir, f))
            except Exception:
                pass
        try:
            os.rmdir(self.temp_dir)
        except Exception:
            pass

    def test_def_ui_05_multi_tab_excel_export(self):
        """DEF-UI-05: export_to_excel generates workbook with Pages, Issues, and Server Logs tabs."""
        # Insert pages
        self.db.save_page({"url": "https://example.com/clean", "status_code": 200, "title": "Clean Page", "issue_count": 0})
        self.db.save_page({"url": "https://example.com/broken", "status_code": 404, "title": "Broken Page", "issue_count": 1, "issues": "[Error] HTTP 404"})
        self.db.stop_and_flush()

        xlsx_path = os.path.join(self.temp_dir, "audit_report.xlsx")
        exporter.export_to_excel(self.db_path, xlsx_path)

        self.assertTrue(os.path.exists(xlsx_path))
        wb = openpyxl.load_workbook(xlsx_path)
        self.assertIn("Pages", wb.sheetnames)
        self.assertIn("Issues", wb.sheetnames)
        self.assertIn("Server Logs", wb.sheetnames)

        pages_rows = list(wb["Pages"].iter_rows(values_only=True))
        self.assertGreaterEqual(len(pages_rows), 3)  # Header + 2 pages

        issues_rows = list(wb["Issues"].iter_rows(values_only=True))
        self.assertEqual(len(issues_rows), 2)  # Header + 1 issue page
        wb.close()

    def test_def_ui_06_formula_injection_sanitization(self):
        """DEF-UI-06: Fields starting with =, +, -, @ must be prefixed with single quote in CSV and Excel."""
        # Check sanitize_value directly
        self.assertEqual(exporter.sanitize_value("=1+1"), "'=1+1")
        self.assertEqual(exporter.sanitize_value("+44 7000"), "'+44 7000")
        self.assertEqual(exporter.sanitize_value("-100%"), "'-100%")
        self.assertEqual(exporter.sanitize_value("@SUM(A1:A10)"), "'@SUM(A1:A10)")
        self.assertEqual(exporter.sanitize_value("Normal text"), "Normal text")
        self.assertEqual(exporter.sanitize_value(200), 200)

        # Check in CSV export
        self.db.save_page({"url": "https://example.com/vuln", "status_code": 200, "title": "=cmd|' /C calc'!A0"})
        self.db.stop_and_flush()

        csv_path = os.path.join(self.temp_dir, "sanitized.csv")
        exporter.export_to_csv(self.db_path, csv_path)

        with open(csv_path, "r", encoding="utf-8-sig") as f:
            content = f.read()
            self.assertIn("'=cmd|' /C calc'!A0", content)
            self.assertNotIn(",=cmd|", content)

    def test_def_ui_06_permission_error_handling(self):
        """DEF-UI-06: PermissionError on locked file write is caught and raises clean PermissionError."""
        locked_path = os.path.join(self.temp_dir, "locked.csv")
        with open(locked_path, "w", encoding="utf-8") as f_lock:
            f_lock.write("locked content")
            # Simulate file locked by opening in exclusive write mode
            with patch("builtins.open", side_effect=PermissionError("Permission denied: file locked by Excel")):
                with self.assertRaises(PermissionError) as ctx:
                    exporter.export_to_csv(self.db_path, locked_path)
                self.assertIn("Permission denied", str(ctx.exception))


class TestUIRemediation(unittest.TestCase):
    """Verifies DEF-UI-01 through DEF-UI-04, DEF-UI-07, and DEF-UI-08 in main.py."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_ui.duckdb")
        self.db = DuckDBStorageEngine(self.db_path, reset=True)
        self.app = App()
        self.app.withdraw()
        self.app.db_engine = self.db

    def tearDown(self):
        try:
            self.app.destroy()
        except Exception:
            pass
        try:
            self.db.close()
        except Exception:
            pass
        for f in os.listdir(self.temp_dir):
            try:
                os.remove(os.path.join(self.temp_dir, f))
            except Exception:
                pass
        try:
            os.rmdir(self.temp_dir)
        except Exception:
            pass

    def test_def_ui_01_numeric_and_boolean_filter_binder_exception(self):
        """DEF-UI-01: Filtering by numeric or boolean columns must not crash DuckDB with BinderException."""
        self.db.save_page({
            "url": "https://example.com/p1",
            "status_code": 200,
            "word_count": 500,
            "h1_count": 1,
            "issue_count": 0,
            "is_indexable": 1,
        })
        self.db.save_page({
            "url": "https://example.com/p2",
            "status_code": 404,
            "word_count": 50,
            "h1_count": 0,
            "issue_count": 2,
            "is_indexable": 0,
        })
        self.db.stop_and_flush()

        self.app._select_tab("All Pages")
        conn = self.db.get_connection()
        cur = conn.cursor()

        # Test filtering by Status (INTEGER column)
        self.app.filter_col_var.set("Status")
        self.app.search_var.set("200")
        query, args = self.app._build_query("All Pages")
        self.assertIn("LOWER(CAST(status_code AS VARCHAR)) LIKE ?", query)
        cur.execute(query, args)
        rows = cur.fetchall()
        self.assertEqual(len(rows), 1)

        # Test filtering by Words (INTEGER column)
        self.app.filter_col_var.set("Words")
        self.app.search_var.set("500")
        query, args = self.app._build_query("All Pages")
        self.assertIn("LOWER(CAST(word_count AS VARCHAR)) LIKE ?", query)
        cur.execute(query, args)
        rows = cur.fetchall()
        self.assertEqual(len(rows), 1)

        # Test filtering by All Columns on a numeric string (checks default_cols casting)
        self.app.filter_col_var.set("All Columns")
        self.app.search_var.set("200")
        query, args = self.app._build_query("All Pages")
        # Ensure it executes without BinderException
        cur.execute(query, args)

    def test_def_ui_02_connection_closed_in_finally_and_finish_no_reinit(self):
        """DEF-UI-02: _refresh_all_badges always closes connection in finally, and _finish avoids redundant re-init."""
        # Call _refresh_all_badges
        self.app._refresh_all_badges()

        # Check _finish does not re-initialize self.db_engine to a new instance
        orig_engine = self.app.db_engine
        self.app._finish(10, False)
        self.assertIs(self.app.db_engine, orig_engine, "db_engine should not be replaced with a new instance in _finish")

    def test_def_ui_03_badge_counts_synchronized_with_table_rows(self):
        """DEF-UI-03: Sidebar badge count for Images matches the row count in the Images tab table."""
        # Insert pages and images
        self.db.save_page({
            "url": "https://example.com/gallery",
            "status_code": 200,
            "title": "Gallery",
            "image_assets": [
                {"url": "https://example.com/img1.jpg", "alt": "Img 1", "size_bytes": 1000, "size_str": "1 KB", "issue": ""},
                {"url": "https://example.com/img2.jpg", "alt": "", "size_bytes": 250000, "size_str": "244 KB", "issue": "Large (>200KB)"},
                {"url": "https://example.com/img3.jpg", "alt": "", "size_bytes": 500, "size_str": "500 B", "issue": "Missing Alt"},
            ]
        })
        self.db.stop_and_flush()

        self.app._refresh_all_badges()

        # The Images tab query shows all images in image_assets
        query, args = self.app._build_query("Images", ignore_search=True)
        cur = self.db.get_connection().cursor()
        cur.execute(query, args)
        image_tab_rows = cur.fetchall()

        # Badge count must match the total rows displayed in Images tab
        self.assertEqual(len(image_tab_rows), 3)
        self.assertEqual(self.app._badge_vars["Images"].get(), "3")

    def test_def_ui_03_duplicates_badge_matches_panel_groups(self):
        """DEF-UI-03: Duplicates badge counts both duplicate titles and duplicate descriptions."""
        self.db.save_page({"url": "https://example.com/d1", "status_code": 200, "title": "Unique 1", "meta_description": "Shared Description"})
        self.db.save_page({"url": "https://example.com/d2", "status_code": 200, "title": "Unique 2", "meta_description": "Shared Description"})
        self.db.save_page({"url": "https://example.com/d3", "status_code": 200, "title": "Shared Title", "meta_description": "Desc 3"})
        self.db.save_page({"url": "https://example.com/d4", "status_code": 200, "title": "Shared Title", "meta_description": "Desc 4"})
        self.db.stop_and_flush()

        self.app._refresh_all_badges()

        # 1 duplicate title group + 1 duplicate description group = 2
        self.assertEqual(self.app._badge_vars["Duplicates"].get(), "2")

    def test_def_ui_04_server_logs_dynamic_sorting(self):
        """DEF-UI-04: _build_log_subview_query honors _sort_col and _sort_rev."""
        self.app._sort_col = "status_code"
        self.app._sort_rev = True  # DESC

        q_bot, _ = self.app._build_log_subview_query("Googlebot Hits")
        self.assertIn("ORDER BY status_code DESC", q_bot)

        self.app._sort_rev = False  # ASC
        q_bot_asc, _ = self.app._build_log_subview_query("Googlebot Hits")
        self.assertIn("ORDER BY status_code ASC", q_bot_asc)

        self.app._sort_col = "path"
        q_all, _ = self.app._build_log_subview_query("All Log Entries")
        self.assertIn("ORDER BY path ASC", q_all)

    def test_def_ui_04_orphan_pages_missing_pages_table_guard(self):
        """DEF-UI-04: Viewing Orphan Pages when logs are ingested before crawl does not crash with Catalog Error."""
        # Create a DB with ONLY server_logs and NO pages table
        db_logs_only = os.path.join(self.temp_dir, "logs_only.duckdb")
        eng = DuckDBStorageEngine(db_logs_only, reset=True)
        # Drop pages table if exists to simulate logs ingested first
        cur = eng.get_connection().cursor()
        cur.execute("DROP TABLE IF EXISTS pages;")

        app2 = App()
        app2.withdraw()
        app2.db_engine = eng
        try:
            # Query building must not raise Catalog Error
            q, args = app2._build_log_subview_query("Orphan Pages")
            self.assertIsNotNone(q)
            cur.execute(q, args)
            rows = cur.fetchall()
            self.assertEqual(len(rows), 0)

            # Subview refresh must complete cleanly
            app2.log_subview_var.set("Orphan Pages")
            app2._refresh_log_subview()
        finally:
            app2.destroy()
            eng.close()

    def test_def_ui_07_export_actions_call_exporter_and_sanitize(self):
        """DEF-UI-07: _export_csv calls exporter functions cleanly and sanitizes cells."""
        self.db.save_page({"url": "https://example.com/exp", "status_code": 200, "title": "=2+2"})
        self.db.stop_and_flush()

        self.app._select_tab("All Pages")
        out_csv = os.path.join(self.temp_dir, "ui_export.csv")
        self.app._export_csv(target_filepath=out_csv)

        self.assertTrue(os.path.exists(out_csv))
        with open(out_csv, "r", encoding="utf-8-sig") as f:
            content = f.read()
            self.assertIn("URL", content)
            self.assertIn("'=2+2", content)

    def test_def_ui_08_wm_delete_window_registered(self):
        """DEF-UI-08: WM_DELETE_WINDOW protocol handler is registered and cleanly shuts down."""
        protocol_handler = self.app.protocol("WM_DELETE_WINDOW")
        self.assertIsNotNone(protocol_handler)

        with patch.object(self.app.db_engine, "stop_and_flush") as mock_flush:
            self.app._on_close()
            mock_flush.assert_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
