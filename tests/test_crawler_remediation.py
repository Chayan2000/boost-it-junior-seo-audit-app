"""
Automated Reproduction & Remediation Test Suite for Network & Crawler Subsystem
Target Codebase: boost-it-local-py
Defects Covered: DEF-NET-01 through DEF-NET-12
File: boost-it-local-py/tests/test_crawler_remediation.py
"""

import os
import sys
import time
import gzip
import queue
import inspect
import sqlite3
import unittest
import threading
from urllib.parse import urlparse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# Add parent directory to sys.path so app modules are importable
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

import crawler
import auditor
import database


class MockHttpHandler(BaseHTTPRequestHandler):
    """Configurable HTTP request handler for reproduction testing."""
    routes = {}

    def log_message(self, format, *args):
        pass  # Suppress console log spam

    def do_GET(self):
        handler_fn = self.routes.get(self.path)
        if not handler_fn:
            # Check prefix or query-stripped path
            path_no_query = self.path.split("?")[0]
            handler_fn = self.routes.get(path_no_query)

        if handler_fn:
            handler_fn(self)
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")


class TestCrawlerRemediationSuite(unittest.TestCase):
    """
    Test suite verifying safe remediation of DEF-NET-01 through DEF-NET-12.
    """

    def setUp(self):
        MockHttpHandler.routes = {}
        self.test_db = os.path.join(parent_dir, "test_remediation_temp.db")
        if os.path.exists(self.test_db):
            try:
                os.remove(self.test_db)
            except OSError:
                pass

    def tearDown(self):
        crawler.stop_crawl()
        if os.path.exists(self.test_db):
            try:
                os.remove(self.test_db)
            except OSError:
                pass

    def _start_mock_server(self, routes):
        MockHttpHandler.routes = routes
        server = ThreadingHTTPServer(("127.0.0.1", 0), MockHttpHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        return server, port

    # =========================================================================
    # DEF-NET-01: Boundary Confinement (External Domain Leakage)
    # =========================================================================
    def test_def_net_01_boundary_confinement_external_redirect(self):
        """
        DEF-NET-01: Boundary confinement.
        Do NOT unconditionally add destination domains from external redirects into allowed_domains.
        Verify destination origin against initial target before expanding.
        """
        def handle_root(handler):
            body = '<html><body><a href="/out-redirect">Out</a><a href="/internal">Internal</a></body></html>'
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_redirect(handler):
            # Redirect to external untrusted domain
            handler.send_response(302)
            handler.send_header("Location", "https://untrusted-external-domain.invalid/malicious")
            handler.end_headers()

        def handle_internal(handler):
            body = '<html><head><title>Internal Page</title></head><body>OK</body></html>'
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        server, port = self._start_mock_server({
            "/": handle_root,
            "/out-redirect": handle_redirect,
            "/internal": handle_internal
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()
            crawl_stats = {}

            def on_done(crawled, stopped):
                crawl_stats["crawled"] = crawled
                crawl_stats["stopped"] = stopped
                done_event.set()

            start_url = f"http://127.0.0.1:{port}/"
            crawler.crawl(
                start_url=start_url,
                max_pages=10,
                max_depth=3,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=10.0), "Crawl timed out!")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, status_code, redirect_url FROM pages;")
                records = {row[0]: (row[1], row[2]) for row in cur.fetchall()}

                # The external domain must NEVER have been crawled
                self.assertNotIn("https://untrusted-external-domain.invalid/malicious", records)
                for u in records:
                    self.assertNotIn("untrusted-external-domain.invalid", u)

                # The internal redirect must be recorded pointing to destination
                redir_url = f"http://127.0.0.1:{port}/out-redirect"
                self.assertIn(redir_url, records)
                self.assertEqual(records[redir_url][0], 302)
                self.assertEqual(records[redir_url][1], "https://untrusted-external-domain.invalid/malicious")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-02: Redirect Status Preservation & Duplicate Title Prevention
    # =========================================================================
    def test_def_net_02_redirect_status_preservation_and_no_duplicate_title(self):
        """
        DEF-NET-02: Redirect status preservation.
        Ensure 301/302 redirects are recorded with their authentic redirect status code
        (not masked as 200), record redirect_url pointing to destination, and do not
        execute duplicate title audit on redirect hops.
        """
        server_port = 0

        def handle_old(handler):
            handler.send_response(301)
            handler.send_header("Location", f"http://127.0.0.1:{server_port}/new-destination")
            handler.end_headers()

        def handle_new(handler):
            body = '<html><head><title>Destination Authentic Title</title></head><body>Welcome</body></html>'
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        server, server_port = self._start_mock_server({
            "/old-url": handle_old,
            "/new-destination": handle_new
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()
            crawl_stats = {}

            def on_done(crawled, stopped):
                crawl_stats["crawled"] = crawled
                done_event.set()

            start_url = f"http://127.0.0.1:{server_port}/old-url"
            crawler.crawl(
                start_url=start_url,
                max_pages=5,
                max_depth=2,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=10.0), "Crawl timed out!")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, status_code, redirect_url, title FROM pages;")
                rows = {r[0]: {"status": r[1], "redirect_url": r[2], "title": r[3]} for r in cur.fetchall()}

                old_url = f"http://127.0.0.1:{server_port}/old-url"
                new_url = f"http://127.0.0.1:{server_port}/new-destination"

                self.assertIn(old_url, rows, "Redirect source URL must be recorded.")
                # Authentic status code 301, NOT masked as 200
                self.assertEqual(rows[old_url]["status"], 301, "301 redirect must be preserved as 301, not masked as 200!")
                self.assertEqual(rows[old_url]["redirect_url"], new_url)

                # Crucial: redirect hop must NOT steal the destination page's title
                self.assertNotEqual(rows[old_url]["title"], "Destination Authentic Title",
                                   "Redirect hop must not inherit destination title (causes false duplicate titles)!")
                self.assertEqual(rows[old_url]["title"], "")

                # Destination page is recorded with status 200 and its own authentic title
                self.assertIn(new_url, rows, "Destination URL must be recorded.")
                self.assertEqual(rows[new_url]["status"], 200)
                self.assertEqual(rows[new_url]["title"], "Destination Authentic Title")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-03: Circular Redirect Loops
    # =========================================================================
    def test_def_net_03_circular_redirect_loops(self):
        """
        DEF-NET-03: Circular redirect loops.
        Catch circular redirect exceptions (CURLE_TOO_MANY_REDIRECTS) and record
        [Error] Circular redirect detected with proper issue tagging rather than generic HTTP 0.
        """
        server_port = 0

        def handle_loop1(handler):
            handler.send_response(302)
            handler.send_header("Location", f"http://127.0.0.1:{server_port}/loop2")
            handler.end_headers()

        def handle_loop2(handler):
            handler.send_response(302)
            handler.send_header("Location", f"http://127.0.0.1:{server_port}/loop1")
            handler.end_headers()

        server, server_port = self._start_mock_server({
            "/loop1": handle_loop1,
            "/loop2": handle_loop2
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"http://127.0.0.1:{server_port}/loop1",
                max_pages=5,
                max_depth=3,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=10.0), "Crawl timed out on circular redirect!")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, status_code, issues, title_issue FROM pages;")
                rows = cur.fetchall()
                self.assertGreater(len(rows), 0, "Expected page record for redirect loop.")
                loop_row = rows[0]
                # Defect 3 check: must not collapse to generic HTTP 0 without explanation
                self.assertIn("[Error] Circular redirect detected", loop_row[2],
                              f"Expected '[Error] Circular redirect detected' in issues, got: {loop_row[2]}")
                self.assertIn("Circular redirect detected", loop_row[3])
                self.assertNotEqual(loop_row[1], 0, "Status code should not be generic 0 for detected redirect loop.")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-04: Thread-Local Curl Handle & Socket Cleanup
    # =========================================================================
    def test_def_net_04_thread_local_curl_handle_cleanup(self):
        """
        DEF-NET-04: Thread-local curl handle and socket cleanup.
        Ensure Session.close() properly cleans up thread-local curl instances across worker threads.
        """
        server, port = self._start_mock_server({
            "/ping": lambda h: (h.send_response(200), h.end_headers(), h.wfile.write(b"pong"))
        })

        try:
            session = crawler.create_pooled_session(concurrency=4)
            # Ensure our PooledSession tracking is active
            self.assertTrue(hasattr(session, "_all_curls"), "Session must track thread-local curl handles.")

            def worker_req():
                try:
                    session.get(f"http://127.0.0.1:{port}/ping", timeout=2)
                except Exception:
                    pass

            threads = [threading.Thread(target=worker_req) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            # Multiple thread-local handles were created and tracked
            self.assertGreaterEqual(len(session._all_curls), 1)

            # Closing session must clean up all thread handles
            session.close()
            self.assertEqual(len(session._all_curls), 0, "All thread-local curl handles must be closed and cleared.")
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-05: Worker Cancellation Responsiveness
    # =========================================================================
    def test_def_net_05_worker_cancellation_responsiveness(self):
        """
        DEF-NET-05: Worker cancellation responsiveness.
        Check _stop_event.is_set() inside resp.iter_content() chunk loops so slow streaming
        downloads terminate promptly without hanging shutdown(wait=True).
        """
        streaming_started = threading.Event()

        def handle_slow_stream(handler):
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            streaming_started.set()
            # Stream slowly for 10 seconds unless interrupted
            for _ in range(50):
                try:
                    handler.wfile.write(b"<p>Slow streaming chunk...</p>\n")
                    handler.wfile.flush()
                    time.sleep(0.2)
                except Exception:
                    break

        server, port = self._start_mock_server({
            "/": handle_slow_stream
        })

        try:
            crawler._stop_event.clear()
            done_event = threading.Event()
            t_start = time.perf_counter()

            th = crawler.crawl(
                start_url=f"http://127.0.0.1:{port}/",
                max_pages=5,
                max_depth=2,
                respect_robots=False,
                concurrency=1,
                db_engine=None,
                ui_queue=queue.Queue(),
                on_done=lambda c, s: done_event.set()
            )

            # Wait until streaming begins
            self.assertTrue(streaming_started.wait(timeout=5.0))
            # Trigger immediate stop
            crawler.stop_crawl()

            # The crawl thread must terminate promptly (< 2.0 seconds), not hang for 10 seconds!
            th_joined = done_event.wait(timeout=3.0)
            t_elapsed = time.perf_counter() - t_start
            self.assertTrue(th_joined, "Crawl worker hung on slow stream instead of stopping promptly!")
            self.assertLess(t_elapsed, 4.0, f"Shutdown took {t_elapsed:.2f}s, expected < 4.0s.")
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-06: Robots.txt RFC 9309 Compliance (Specific UA Precedence)
    # =========================================================================
    def test_def_net_06_robots_rfc9309_specific_user_agent_precedence(self):
        """
        DEF-NET-06: Robots.txt RFC 9309 compliance.
        Specific user-agent rules take precedence over wildcard * (do not use 'or').
        """
        # Case A: BoostItLocal Disallowed, Wildcard Allowed
        robots_txt_a = """
User-agent: BoostItLocal
Disallow: /admin/

User-agent: *
Allow: /
"""
        checker_a = crawler._build_robots_checker(robots_txt_a, "https://example.com")
        # Under RFC 9309, BoostItLocal MUST be disallowed for /admin/
        self.assertFalse(checker_a("https://example.com/admin/dashboard"),
                         "Specific Disallow for BoostItLocal was overridden by wildcard Allow!")
        self.assertTrue(checker_a("https://example.com/public/page"))

        # Case B: Specific rules for BoostItLocal with Allow overriding Disallow
        robots_txt_b = """
User-agent: BoostItLocal
Allow: /special/
Disallow: /

User-agent: *
Disallow: /
"""
        checker_b = crawler._build_robots_checker(robots_txt_b, "https://example.com")
        self.assertTrue(checker_b("https://example.com/special/open"),
                        "Specific Allow for BoostItLocal must permit access even if wildcard Disallow.")
        self.assertFalse(checker_b("https://example.com/other/secret"))

    # =========================================================================
    # DEF-NET-07: Robots Path Validation Retains Query Parameters
    # =========================================================================
    def test_def_net_07_robots_path_validation_retains_query_parameters(self):
        """
        DEF-NET-07: Robots path validation.
        Retain query parameters when testing URL paths against robots rules.
        """
        robots_txt = """
User-agent: *
Disallow: /*?sort=
Disallow: /*?filter=
"""
        checker = crawler._build_robots_checker(robots_txt, "https://example.com")

        # Check checker directly with path and query
        self.assertFalse(checker("https://example.com/products?sort=price"))
        self.assertTrue(checker("https://example.com/products"))

        # Test live crawl: buggy crawler checked is_allowed(p.path), stripping query and crawling disallowed link
        server_port = 0
        def handle_robots(h):
            h.send_response(200)
            h.send_header("Content-Type", "text/plain")
            h.end_headers()
            h.wfile.write(b"User-agent: *\nDisallow: /*?sort=\n")

        def handle_home(h):
            body = '<html><body><a href="/products?sort=price">Disallowed Link</a><a href="/products?view=list">Allowed Link</a></body></html>'
            h.send_response(200)
            h.send_header("Content-Type", "text/html; charset=utf-8")
            h.end_headers()
            h.wfile.write(body.encode("utf-8"))

        def handle_prod(h):
            h.send_response(200)
            h.send_header("Content-Type", "text/html; charset=utf-8")
            h.end_headers()
            h.wfile.write(b"<html><head><title>Product</title></head><body>Product</body></html>")

        server, server_port = self._start_mock_server({
            "/robots.txt": handle_robots,
            "/": handle_home,
            "/products": handle_prod
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"http://127.0.0.1:{server_port}/",
                max_pages=10,
                max_depth=2,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=10.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url FROM pages;")
                crawled = [r[0] for r in cur.fetchall()]

                # The URL with ?sort=price MUST NOT be crawled!
                disallowed_url = f"http://127.0.0.1:{server_port}/products?sort=price"
                self.assertNotIn(disallowed_url, crawled,
                                 "Robots path validation stripped query parameters, erroneously crawling disallowed URL!")
                # The URL with ?view=list MUST be crawled
                allowed_url = f"http://127.0.0.1:{server_port}/products?view=list"
                self.assertIn(allowed_url, crawled)
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-08: WAF / Cloudflare Challenge Handling & No Link Harvesting
    # =========================================================================
    def test_def_net_08_waf_cloudflare_challenge_handling(self):
        """
        DEF-NET-08: WAF/Cloudflare challenge handling.
        Detect 403/429/503 Cloudflare challenge signatures, handle Retry-After backoff,
        and do not harvest internal links from challenge error pages.
        """
        challenge_html = """<!DOCTYPE html>
<html>
<head><title>Just a Moment...</title></head>
<body>
    <h1>Attention Required! | Cloudflare</h1>
    <div id="challenge-platform">Please verify you are human</div>
    <a href="/cdn-cgi/challenge-platform/h/b/orchestrate/chk_api/challenge">Token Verify</a>
    <a href="/cdn-cgi/l/chk_jsch">JS Challenge</a>
</body>
</html>"""

        def handle_challenge(handler):
            handler.send_response(403)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.send_header("cf-mitigated", "challenge")
            handler.send_header("Server", "cloudflare")
            handler.send_header("Retry-After", "0.2")
            handler.end_headers()
            handler.wfile.write(challenge_html.encode("utf-8"))

        server, port = self._start_mock_server({
            "/": handle_challenge
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"http://127.0.0.1:{port}/",
                max_pages=5,
                max_depth=2,
                respect_robots=False,
                concurrency=1,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=10.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, status_code, issues, title_issue FROM pages;")
                rows = cur.fetchall()
                self.assertEqual(len(rows), 1, "Challenge page must not spawn extra crawl pages!")
                row = rows[0]
                self.assertEqual(row[1], 403)
                self.assertIn("[Error] WAF / Bot Challenge Detected", row[2],
                              f"Expected WAF challenge issue tagging, got: {row[2]}")

                # Verify NO links from challenge page were harvested into link_edges or pages
                cur.execute("SELECT url FROM pages WHERE url LIKE '%challenge-platform%' OR url LIKE '%chk_jsch%';")
                challenge_pages = cur.fetchall()
                self.assertEqual(len(challenge_pages), 0, "Crawler must NOT harvest links from WAF challenge pages!")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-09: Relative <base href> Resolution
    # =========================================================================
    def test_def_net_09_relative_base_href_resolution(self):
        """
        DEF-NET-09: Relative <base href> resolution.
        Correctly resolve relative <base> tags against document URL.
        """
        html_doc = """<!DOCTYPE html>
<html>
<head>
    <base href="/docs/">
    <title>Documentation Index</title>
</head>
<body>
    <a href="getting-started">Getting Started Guide</a>
    <a href="/about">About Us</a>
</body>
</html>"""
        server_port = 0

        def handle_index(handler):
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(html_doc.encode("utf-8"))

        def handle_guide(handler):
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(b"<html><head><title>Guide</title></head><body>Guide page</body></html>")

        def handle_about(handler):
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(b"<html><head><title>About</title></head><body>About page</body></html>")

        server, server_port = self._start_mock_server({
            "/": handle_index,
            "/docs/getting-started": handle_guide,
            "/about": handle_about
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"http://127.0.0.1:{server_port}/",
                max_pages=5,
                max_depth=2,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=10.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url FROM pages;")
                crawled = [r[0] for r in cur.fetchall()]

                expected_doc = f"http://127.0.0.1:{server_port}/docs/getting-started"
                self.assertIn(expected_doc, crawled,
                              "Relative base tag /docs/ was not resolved against document URL, link was dropped!")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-10: Sitemap Index Recursion & Gzip Sitemaps
    # =========================================================================
    def test_def_net_10_sitemap_index_recursion_and_gzip(self):
        """
        DEF-NET-10: Sitemap Index recursion & gzip.
        Recursively discover sitemaps inside <sitemapindex> and support .xml.gz sitemaps via gzip.decompress.
        """
        server_port = 0

        def handle_sitemap_index(handler):
            content = f"""<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <sitemap>
        <loc>http://127.0.0.1:{server_port}/sub-sitemap.xml.gz</loc>
    </sitemap>
</sitemapindex>"""
            handler.send_response(200)
            handler.send_header("Content-Type", "application/xml; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(content.encode("utf-8"))

        def handle_sub_sitemap_gz(handler):
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url><loc>http://127.0.0.1:{server_port}/gzip-exclusive-page</loc></url>
</urlset>"""
            compressed = gzip.compress(xml.encode("utf-8"))
            handler.send_response(200)
            handler.send_header("Content-Type", "application/x-gzip")
            handler.end_headers()
            handler.wfile.write(compressed)

        def handle_gzip_page(handler):
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(b"<html><head><title>Gzip Discovered</title></head><body>Discovered</body></html>")

        server, server_port = self._start_mock_server({
            "/": lambda h: (h.send_response(200), h.send_header("Content-Type", "text/html"), h.end_headers(), h.wfile.write(b"<html>Home</html>")),
            "/sitemap.xml": handle_sitemap_index,
            "/sub-sitemap.xml.gz": handle_sub_sitemap_gz,
            "/gzip-exclusive-page": handle_gzip_page
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"http://127.0.0.1:{server_port}/",
                max_pages=10,
                max_depth=2,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=10.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url FROM pages;")
                crawled = [r[0] for r in cur.fetchall()]

                expected_page = f"http://127.0.0.1:{server_port}/gzip-exclusive-page"
                self.assertIn(expected_page, crawled,
                              "Page listed inside compressed sub-sitemap of a sitemapindex was not discovered!")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # DEF-NET-11: Default Impersonation chrome120
    # =========================================================================
    def test_def_net_11_default_impersonation_chrome120(self):
        """
        DEF-NET-11: Default impersonation.
        Default to chrome120 (as specified in ORIGINAL_REQUEST.md).
        """
        sig = inspect.signature(crawler.create_pooled_session)
        param = sig.parameters.get("impersonate")
        self.assertIsNotNone(param, "create_pooled_session must accept 'impersonate' parameter.")
        self.assertEqual(param.default, "chrome120",
                         f"Default impersonation should be 'chrome120', got: {param.default}")

    # =========================================================================
    # DEF-NET-12: Elapsed Response Time Metric
    # =========================================================================
    def test_def_net_12_elapsed_response_time_measurement(self):
        """
        DEF-NET-12: Elapsed response time.
        Measure true total elapsed response time instead of hardcoding response_time_ms to TTFB.
        """
        def handle_stream(handler):
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            # Send initial chunk quickly, then simulate body transfer latency
            handler.wfile.write(b"<html><head><title>Delayed Download</title></head><body>")
            handler.wfile.flush()
            time.sleep(0.3)  # 300ms transfer time
            handler.wfile.write(b"<p>Complete content</p></body></html>")
            handler.wfile.flush()

        server, port = self._start_mock_server({
            "/": handle_stream
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"http://127.0.0.1:{port}/",
                max_pages=5,
                max_depth=1,
                respect_robots=False,
                concurrency=1,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=10.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, ttfb_ms, response_time_ms FROM pages;")
                rows = cur.fetchall()
                self.assertEqual(len(rows), 1)
                row = rows[0]
                ttfb = row[1]
                total_time = row[2]

                self.assertGreaterEqual(total_time, 250.0,
                                       f"Total response time should reflect transfer time (>=250ms), got: {total_time}ms")
                self.assertGreater(total_time, ttfb,
                                   f"Total response time ({total_time}ms) must be greater than TTFB ({ttfb}ms)")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
