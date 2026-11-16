"""
tests/test_end_to_end_site.py

Regression cover for the crawl/finalisation behaviour that unit tests miss:
sitemap depth, orphan detection, canonical-chain validation, robots honouring,
lazy-image extraction, hidden-content exclusion and the noindex+canonical conflict.

Serves a six-page site on localhost, crawls it with the real crawler, runs the
real cross-page validators and asserts the stored result.
"""

import http.server
import os
import socketserver
import sys
import tempfile
import threading
import unittest
from urllib.parse import urlparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import auditor  # noqa: E402
import crawler  # noqa: E402
from boost_it.repositories.database import DuckDBStorageEngine  # noqa: E402
from boost_it.repositories.page_repository import PageRepository  # noqa: E402

PAGES = {
    "/": """<html lang="en"><head><title>Home page title that is long enough ok</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="description" content="A home page description that is comfortably over seventy characters so it is fine.">
      <link rel="canonical" href="/"></head>
      <body><h1>Home</h1><a href="/a">A</a> <a href="/b">B</a> <a href="/lazy">Lazy</a>
      <a href="/noindex-canon">NC</a></body></html>""",
    "/a": """<html lang="en"><head><title>Page A title that is long enough to pass</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="description" content="Page A has a description that is comfortably over seventy characters long.">
      <link rel="canonical" href="/b"></head>
      <body><h1>Page A</h1><a href="/b">B</a></body></html>""",
    "/b": """<html lang="en"><head><title>Page B title that is long enough to pass</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="description" content="Page B has a description that is comfortably over seventy characters long.">
      <link rel="canonical" href="/a"></head>
      <body><h1>Page B</h1><a href="/a">A</a></body></html>""",
    # only reachable through the sitemap
    "/orphan-in-sitemap": """<html lang="en"><head><title>Orphan page title long enough to pass</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="description" content="An orphan page with a description comfortably over seventy characters long.">
      <link rel="canonical" href="/orphan-in-sitemap"></head>
      <body><h1>Orphan</h1></body></html>""",
    # lazy images, hidden/template H1s, no viewport
    "/lazy": """<html lang="en"><head><title>Lazy image page title long enough ok</title>
      <meta name="description" content="A page with lazy images and a description over seventy characters long for sure.">
      <link rel="canonical" href="/lazy"></head>
      <body>
        <template><h1>Template H1</h1></template>
        <div style="display:none"><h1>Hidden H1</h1></div>
        <h1>Visible H1</h1>
        <img data-src="/img/lazy-1.jpg" alt="has alt">
        <img data-src="/img/lazy-2.jpg">
        <img srcset="/img/srcset-1.jpg 1x, /img/srcset-2.jpg 2x">
        <picture><source srcset="/img/pic-1.webp"><img data-lazy="/img/pic-1.jpg"></picture>
      </body></html>""",
    # contradictory directives
    "/noindex-canon": """<html lang="en"><head><title>Noindex canonical conflict page title</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="robots" content="noindex">
      <meta name="description" content="A noindex page that also points a canonical at another URL, a real conflict.">
      <link rel="canonical" href="/a"></head>
      <body><h1>NC</h1></body></html>""",
    "/blocked": """<html lang="en"><head><title>Blocked page title that is long enough ok</title></head>
      <body><h1>Blocked</h1></body></html>""",
}

SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>{base}/</loc></url>
  <url><loc>{base}/a</loc></url>
  <url><loc>{base}/b</loc></url>
  <url><loc>{base}/orphan-in-sitemap</loc></url>
  <url><loc>{base}/lazy</loc></url>
  <url><loc>{base}/noindex-canon</loc></url>
</urlset>"""

ROBOTS = """User-agent: *
Disallow: /blocked
Sitemap: {base}/sitemap.xml
"""


class _Handler(http.server.BaseHTTPRequestHandler):
    base = ""

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/robots.txt":
            body, ctype, status = ROBOTS.format(base=self.base).encode(), "text/plain", 200
        elif path == "/sitemap.xml":
            body, ctype, status = SITEMAP.format(base=self.base).encode(), "application/xml", 200
        elif path in PAGES:
            body, ctype, status = PAGES[path].encode(), "text/html; charset=utf-8", 200
        else:
            body = b"<html><head><title>Not found</title></head><body><h1>Not found</h1></body></html>"
            ctype, status = "text/html", 404
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class TestEndToEndCrawl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Handler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        _Handler.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = DuckDBStorageEngine(os.path.join(self.tmp, "e2e.duckdb"), reset=True)
        self.probe_calls = 0
        self._real_probe = auditor._probe_image_sizes

        def _counting(urls):
            self.probe_calls += 1
            return self._real_probe(urls)

        auditor._probe_image_sizes = _counting

    def tearDown(self):
        auditor._probe_image_sizes = self._real_probe
        try:
            self.db.close()
        except Exception:
            pass

    def _crawl(self):
        done = {}
        # Use the public entry point: it clears the module-level stop/pause
        # events, which other tests in the same process may have left set.
        thread = crawler.crawl(
            _Handler.base + "/", 50, 3, True, 4, self.db, None,
            lambda total, stopped: done.update(total=total, stopped=stopped),
            {"crawl_delay": 0, "concurrency": 4, "js_rendering": False,
             "user_agent": "Mozilla/5.0", "regex_ignore": ""},
        )
        thread.join(timeout=120)
        self.assertFalse(thread.is_alive(), "crawl did not finish within 120s")
        self.done = done
        repo = PageRepository(self.db)
        repo.validate_canonicals()
        repo.validate_hreflangs()
        repo.calculate_orphans()

        conn = self.db.get_connection()
        rows = {}
        for r in conn.execute(
                "SELECT url, status_code, crawl_depth, h1_count, COALESCE(issues, '') FROM pages"):
            rows[urlparse(r[0]).path or "/"] = {
                "url": r[0], "status": r[1], "depth": r[2], "h1": r[3], "issues": r[4] or "",
            }
        self.rows = rows
        self.image_assets = conn.execute("SELECT COUNT(*) FROM image_assets").fetchone()[0]
        return rows

    def test_crawl_respects_robots_and_reaches_sitemap_only_urls(self):
        rows = self._crawl()
        self.assertGreaterEqual(self.done.get("total", 0), 6)
        self.assertNotIn("/blocked", rows, "robots.txt-disallowed URL must not be crawled")
        self.assertIn("/orphan-in-sitemap", rows, "sitemap-only URL must be crawled")

    def test_sitemap_urls_are_depth_one_not_zero(self):
        rows = self._crawl()
        self.assertEqual(rows["/"]["depth"], 0, "only the seed URL is depth 0")
        self.assertEqual(rows["/orphan-in-sitemap"]["depth"], 1,
                         "sitemap URLs used to be queued at depth 0, breaking depth and orphan logic")

    def test_orphan_detection_flags_sitemap_only_page(self):
        rows = self._crawl()
        self.assertIn("[Orphan]", rows["/orphan-in-sitemap"]["issues"])
        self.assertNotIn("[Orphan]", rows["/"]["issues"], "the seed page is not an orphan")

    def test_canonical_loop_is_detected(self):
        rows = self._crawl()
        self.assertIn("Canonical Loop", rows["/a"]["issues"])
        self.assertIn("Canonical Loop", rows["/b"]["issues"])

    def test_hidden_and_template_headings_are_ignored(self):
        rows = self._crawl()
        self.assertEqual(rows["/lazy"]["h1"], 1, "template/display:none H1 must not count")

    def test_lazy_srcset_and_picture_images_are_audited(self):
        self._crawl()
        self.assertGreaterEqual(self.image_assets, 4,
                                "data-src, srcset and <picture> sources must produce image rows")

    def test_noindex_with_external_canonical_is_flagged(self):
        rows = self._crawl()
        self.assertIn("Conflicting signals", rows["/noindex-canon"]["issues"])

    def test_crawl_does_not_probe_image_sizes(self):
        self._crawl()
        self.assertEqual(self.probe_calls, 0,
                         "image byte-size probing must be opt-in (it was 1 blocking HEAD per image)")


if __name__ == "__main__":
    unittest.main()
