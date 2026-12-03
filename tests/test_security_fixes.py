"""
tests/test_security_fixes.py
Regression tests for the 2.5.5 fixes found by the Ponytail-style audit:
  1. crawled URLs cannot inject HTML/JavaScript into the HTML/PDF report
  2. a gzip bomb sitemap cannot blow up memory
  3. saved audits of host:port sites get a Windows-safe file name
  4. "Mask Visitor IPs" masks IPv6 as well as IPv4
"""

import gzip
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import crawler
import boost_it.ui.views.main_window as mw
from main import App
from database import DuckDBStorageEngine

EVIL_QUOTE = "https://evil.example/a'onmouseover='alert(1)'x"
EVIL_TAG = "https://evil.example/x<script>alert(1)</script>"


class _AppBase(unittest.TestCase):
    def setUp(self):
        self._patches = [mock.patch.object(mw, "load_settings", lambda: {}),
                         mock.patch.object(mw, "save_settings", lambda d: None),
                         mock.patch.object(mw.messagebox, "showinfo", lambda *a, **k: None),
                         mock.patch.object(mw.messagebox, "showerror", lambda *a, **k: None)]
        for p in self._patches:
            p.start()
        self.tmp = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp, "sec.duckdb")
        self.db = DuckDBStorageEngine(self.db_path, reset=True)
        self.app = App()
        self.app.withdraw()
        self.app.db_engine = self.db

    def tearDown(self):
        for closer in (self.app.destroy, lambda: self.app.db_engine and self.app.db_engine.close()):
            try:
                closer()
            except Exception:
                pass
        for p in reversed(self._patches):
            p.stop()


class TestReportEscaping(_AppBase):
    def test_crawled_urls_cannot_inject_markup(self):
        self.db.save_page({"url": EVIL_QUOTE, "status_code": 404, "title": "",
                           "issue_count": 1, "issues": "[Error] HTTP 404"})
        self.db.save_page({"url": EVIL_TAG, "status_code": 200, "title": "x<b>t</b>",
                           "meta_robots": "noindex", "is_indexable": False,
                           "issue_count": 1, "issues": "[Error] <img src=x onerror=alert(2)>"})
        self.db.stop_and_flush()
        self.app.url_var.set("https://evil.example/")
        report, _domain = self.app._get_html_report_string()
        self.assertTrue(report)
        self.assertNotIn("<script>alert", report)
        self.assertNotIn("'onmouseover=", report)
        self.assertNotIn("<img src=x", report)
        self.assertIn("&lt;script&gt;", report)     # still shown, as text
        self.assertIn("&#x27;onmouseover=", report)

    def test_link_helper(self):
        self.assertIn("href='https://a.example/?q=1&amp;r=2'",
                      mw._report_link("https://a.example/?q=1&r=2"))
        self.assertNotIn("href", mw._report_link("javascript:alert(1)"))


class TestGzipBomb(unittest.TestCase):
    def test_output_is_capped_without_inflating_everything(self):
        bomb = gzip.compress(b"\0" * 200_000_000, compresslevel=9)   # ~0.2 MB on the wire
        t0 = time.time()
        out = crawler._gunzip_capped(bomb, limit=1_000_000)
        self.assertEqual(len(out), 1_000_000)
        self.assertLess(time.time() - t0, 2.0)

    def test_normal_sitemap_round_trips(self):
        xml = b"<?xml version='1.0'?><urlset><url><loc>https://a.example/</loc></url></urlset>"
        self.assertEqual(crawler._gunzip_capped(gzip.compress(xml)), xml)


class TestSafeFilenames(_AppBase):
    def test_helper(self):
        self.assertEqual(mw._safe_filename("localhost:8000"), "localhost_8000")
        self.assertEqual(mw._safe_filename("example.com"), "example_com")
        self.assertEqual(mw._safe_filename(""), "site")
        for bad in ':\\/*?"<>|':
            self.assertNotIn(bad, mw._safe_filename(f"a{bad}b.example:1"))

    def test_saved_audit_of_host_with_port_has_no_colon(self):
        self.db.save_page({"url": "http://localhost:8000/", "status_code": 200, "title": "Home",
                           "issue_count": 0, "issues": ""})
        self.db.stop_and_flush()
        self.app.url_var.set("localhost:8000")
        appdata = os.path.join(self.tmp, "appdata")
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": appdata}):
            self.app._save_audit()
        saved = os.listdir(os.path.join(appdata, "BoostItJunior", "SavedAudits"))
        self.assertEqual(len(saved), 1)
        self.assertTrue(saved[0].startswith("localhost_8000_"))
        self.assertTrue(saved[0].endswith(".seospider"))
        self.assertNotIn(":", saved[0])


class TestIPv6Masking(unittest.TestCase):
    LOG = (
        '203.0.113.7 - - [02/Dec/2026:10:00:00 +0000] "GET /a HTTP/1.1" 200 5 "-" "Googlebot"\n'
        '2001:db8:85a3::8a2e:370:7334 - - [02/Dec/2026:10:00:01 +0000] "GET /b HTTP/1.1" 200 5 "-" "Googlebot"\n'
        '::1 - - [02/Dec/2026:10:00:02 +0000] "GET /c HTTP/1.1" 200 5 "-" "curl"\n'
    )

    def ingest(self, mask):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "access.log")
        with open(path, "w") as fh:
            fh.write(self.LOG)
        db = DuckDBStorageEngine(os.path.join(tmp, "l.duckdb"), reset=True)
        try:
            db.ingest_server_logs(path, mask_ips=mask)
            cur = db.get_connection().cursor()
            cur.execute("SELECT ip_address FROM server_logs ORDER BY id")
            return [r[0] for r in cur.fetchall()]
        finally:
            db.close()

    def test_masked(self):
        self.assertEqual(self.ingest(True), ["203.0.113.0", "2001:db8:85a3::", "::"])

    def test_unmasked_keeps_full_addresses(self):
        self.assertEqual(self.ingest(False), ["203.0.113.7", "2001:db8:85a3::8a2e:370:7334", "::1"])


if __name__ == "__main__":
    unittest.main()
