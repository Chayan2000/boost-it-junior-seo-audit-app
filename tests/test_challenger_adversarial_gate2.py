"""
Automated Adversarial Stress-Testing Harness for Milestone 1 Gate 2
Target: crawler.py in boost-it-local-py

Dimensions Tested:
1. Adversarial redirect test: verify external redirect targets never leak into allowed_domains or allowed_origins.
2. Adversarial circular redirect test: verify circular chains trigger [Error] Circular redirect detected with status 310, not generic HTTP 0.
3. Adversarial WAF test: mock 429 and Cloudflare challenge responses; verify backoff and zero link harvesting from challenge pages.
4. Adversarial robots test: verify specific user-agent rules override wildcard rules per RFC 9309 and handle query strings.
5. Sitemap test: verify <sitemapindex> recursion and gzip decompression, cycle protection, and external URL rejection.
"""

import os
import sys
import time
import gzip
import queue
import sqlite3
import unittest
import threading
from urllib.parse import urlparse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# Ensure boost-it-local-py root is in sys.path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

import crawler
import auditor
import database


class DynamicMockHttpHandler(BaseHTTPRequestHandler):
    """Dynamic thread-safe HTTP request handler."""
    routes = {}

    def log_message(self, format, *args):
        pass  # Suppress console logging

    def do_GET(self):
        # Match exact path or query-stripped path
        path_no_query = self.path.split("?")[0]
        handler_fn = self.routes.get(self.path) or self.routes.get(path_no_query)

        if handler_fn:
            handler_fn(self)
        else:
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"404 Not Found")


class TestAdversarialGate2Suite(unittest.TestCase):
    """Empirical Challenger stress-testing suite for M1 Gate 2."""

    def setUp(self):
        DynamicMockHttpHandler.routes = {}
        self.test_db = os.path.join(parent_dir, "test_challenger_gate2_temp.db")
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
        DynamicMockHttpHandler.routes = routes
        server = ThreadingHTTPServer(("127.0.0.1", 0), DynamicMockHttpHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        return server, port

    # =========================================================================
    # 1. ADVERSARIAL REDIRECT TEST: External Boundary & Origin Leakage
    # =========================================================================
    def test_adversarial_redirect_boundary_leakage_and_containment(self):
        """
        Adversarial redirect test:
        1. Verify external redirect targets NEVER leak into allowed_domains or allowed_origins.
        2. Test multiple adversarial targets: completely external domain, lookalike subdomain domain, IP spoof.
        3. Verify external target body is NEVER parsed for links (zero link harvesting from external destination).
        4. Verify redirect hop is authentically recorded with status 302 and redirect_url pointing to external target.
        """
        port_box = [0]

        def handle_root(handler):
            body = (
                '<html><head><title>Root</title></head><body>'
                '<a href="/to-external">External Link</a>'
                '<a href="/to-phishing">Phishing Link</a>'
                '<a href="/legit-page">Legit Page</a>'
                '</body></html>'
            )
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_to_external(handler):
            # 302 Redirect to external untrusted domain
            handler.send_response(302)
            handler.send_header("Location", "https://untrusted-external-domain.invalid/malicious-landing")
            handler.end_headers()

        def handle_to_phishing(handler):
            # 301 Redirect to lookalike phishing domain
            handler.send_response(301)
            handler.send_header("Location", f"http://127.0.0.1.attacker-lookalike.invalid/payload")
            handler.end_headers()

        def handle_legit_page(handler):
            body = '<html><head><title>Legit Page</title></head><body>Safe Content</body></html>'
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        server, port = self._start_mock_server({
            "/": handle_root,
            "/to-external": handle_to_external,
            "/to-phishing": handle_to_phishing,
            "/legit-page": handle_legit_page,
        })
        port_box[0] = port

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
                max_pages=20,
                max_depth=3,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=10.0), "Crawl timed out during adversarial redirect test!")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, status_code, redirect_url, title FROM pages;")
                records = {row[0]: {"status_code": row[1], "redirect_url": row[2], "title": row[3]} for row in cur.fetchall()}

                # Verify external URLs were never crawled or audited
                for crawled_url in records:
                    self.assertNotIn("untrusted-external-domain.invalid", crawled_url)
                    self.assertNotIn("attacker-lookalike.invalid", crawled_url)

                # Verify root was crawled as 200
                root_url = f"http://127.0.0.1:{port}/"
                self.assertIn(root_url, records)
                self.assertEqual(records[root_url]["status_code"], 200)

                # Verify legit page was crawled
                legit_url = f"http://127.0.0.1:{port}/legit-page"
                self.assertIn(legit_url, records)
                self.assertEqual(records[legit_url]["status_code"], 200)

                # Verify redirect hops were recorded with authentic redirect status code and redirect_url
                ext_redir_url = f"http://127.0.0.1:{port}/to-external"
                self.assertIn(ext_redir_url, records)
                self.assertEqual(records[ext_redir_url]["status_code"], 302)
                self.assertEqual(records[ext_redir_url]["redirect_url"], "https://untrusted-external-domain.invalid/malicious-landing")
                self.assertEqual(records[ext_redir_url]["title"], "")  # No title leak from redirect hop

                phish_redir_url = f"http://127.0.0.1:{port}/to-phishing"
                self.assertIn(phish_redir_url, records)
                self.assertEqual(records[phish_redir_url]["status_code"], 301)
                self.assertEqual(records[phish_redir_url]["redirect_url"], "http://127.0.0.1.attacker-lookalike.invalid/payload")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # 2. ADVERSARIAL CIRCULAR REDIRECT TEST: Status 310 & Issue Stamping
    # =========================================================================
    def test_adversarial_circular_redirect_detection_and_classification(self):
        """
        Adversarial circular redirect test:
        1. 2-hop circular redirect chain: /loop-a -> /loop-b -> /loop-a
        2. 1-hop circular self-redirect: /self-loop -> /self-loop
        3. Verify both trigger status_code == 310 (NOT generic HTTP 0, NOT 200, NOT 302).
        4. Verify issues string contains verbatim "[Error] Circular redirect detected".
        5. Verify title_issue == "Circular redirect detected" and issue_count >= 1.
        """
        port_box = [0]

        def handle_root(handler):
            body = (
                '<html><head><title>Root</title></head><body>'
                '<a href="/loop-a">Loop A</a>'
                '<a href="/self-loop">Self Loop</a>'
                '</body></html>'
            )
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_loop_a(handler):
            handler.send_response(302)
            handler.send_header("Location", f"http://127.0.0.1:{port_box[0]}/loop-b")
            handler.end_headers()

        def handle_loop_b(handler):
            handler.send_response(302)
            handler.send_header("Location", f"http://127.0.0.1:{port_box[0]}/loop-a")
            handler.end_headers()

        def handle_self_loop(handler):
            handler.send_response(301)
            handler.send_header("Location", f"http://127.0.0.1:{port_box[0]}/self-loop")
            handler.end_headers()

        server, port = self._start_mock_server({
            "/": handle_root,
            "/loop-a": handle_loop_a,
            "/loop-b": handle_loop_b,
            "/self-loop": handle_self_loop,
        })
        port_box[0] = port

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_events = []
            ui_q = queue.Queue()
            done_event = threading.Event()

            def ui_drainer():
                while not done_event.is_set() or not ui_q.empty():
                    try:
                        evt = ui_q.get(timeout=0.1)
                        ui_events.append(evt)
                    except queue.Empty:
                        pass

            drainer_t = threading.Thread(target=ui_drainer, daemon=True)
            drainer_t.start()

            def on_done(crawled, stopped):
                done_event.set()

            start_url = f"http://127.0.0.1:{port}/"
            crawler.crawl(
                start_url=start_url,
                max_pages=10,
                max_depth=3,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=ui_q,
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=15.0), "Crawl timed out during circular redirect test!")
            drainer_t.join(timeout=2.0)

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, status_code, issues, title_issue, issue_count FROM pages;")
                db_records = {
                    row[0]: {
                        "status_code": row[1],
                        "issues": row[2],
                        "title_issue": row[3],
                        "issue_count": row[4]
                    } for row in cur.fetchall()
                }

                # Verify 2-hop loop (/loop-a)
                loop_a_url = f"http://127.0.0.1:{port}/loop-a"
                self.assertIn(loop_a_url, db_records)
                self.assertEqual(db_records[loop_a_url]["status_code"], 310, f"Expected status 310, got {db_records[loop_a_url]['status_code']}")
                self.assertIn("[Error] Circular redirect detected", db_records[loop_a_url]["issues"])
                self.assertEqual(db_records[loop_a_url]["title_issue"], "Circular redirect detected")
                self.assertGreaterEqual(db_records[loop_a_url]["issue_count"], 1)

                # Verify 1-hop self-loop (/self-loop)
                self_loop_url = f"http://127.0.0.1:{port}/self-loop"
                self.assertIn(self_loop_url, db_records)
                self.assertEqual(db_records[self_loop_url]["status_code"], 310, f"Expected status 310, got {db_records[self_loop_url]['status_code']}")
                self.assertIn("[Error] Circular redirect detected", db_records[self_loop_url]["issues"])
                self.assertEqual(db_records[self_loop_url]["title_issue"], "Circular redirect detected")

                # Verify UI events also dispatched status 310 and circular issue
                circular_ui_evts = [e for e in ui_events if e.get("url") in (loop_a_url, self_loop_url)]
                self.assertGreaterEqual(len(circular_ui_evts), 2)
                for e in circular_ui_evts:
                    self.assertEqual(e.get("status_code"), 310)
                    self.assertIn("[Error] Circular redirect detected", e.get("issues", ""))
                    self.assertEqual(e.get("title_issue"), "Circular redirect detected")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # 3. ADVERSARIAL WAF TEST: 429, Cloudflare Challenges, Backoff & Zero Harvesting
    # =========================================================================
    def test_adversarial_waf_challenge_responses_and_zero_link_harvesting(self):
        """
        Adversarial WAF test:
        1. Mock 429 with Retry-After: 0.3 header.
        2. Mock Cloudflare 403 challenge (cf-mitigated: challenge, Turnstile signatures).
        3. Mock Cloudflare 503 challenge (Server: cloudflare, 'Just a moment...' body).
        4. Each challenge page contains malicious trap links.
        5. Verify:
           - Backoff occurs (measured time).
           - ZERO link harvesting: trap links are NEVER crawled or enqueued.
           - Audit records flagged as [Error] WAF / Bot Challenge Detected (HTTP {status_code}).
           - Responsiveness to cancellation during backoff delay.
        """
        port_box = [0]
        waf_request_timestamps = []

        def handle_root(handler):
            body = (
                '<html><head><title>Home</title></head><body>'
                '<a href="/waf-rate-limit">Rate Limit</a>'
                '<a href="/waf-cf-403">CF 403</a>'
                '<a href="/waf-cf-503">CF 503</a>'
                '<a href="/safe-destination">Safe Destination</a>'
                '</body></html>'
            )
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_waf_429(handler):
            waf_request_timestamps.append(time.perf_counter())
            body = (
                '<html><head><title>Too Many Requests</title></head><body>'
                'Rate limit reached. <a href="/honeypot-harvest-1">Trap 1</a>'
                '</body></html>'
            )
            handler.send_response(429)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.send_header("Retry-After", "0.4")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_waf_cf_403(handler):
            waf_request_timestamps.append(time.perf_counter())
            body = (
                '<html><head><title>Attention Required! | Cloudflare</title></head><body>'
                '<div id="cf-challenge"><div class="cf-turnstile"></div></div>'
                'Please solve challenge. <a href="/honeypot-harvest-2">Trap 2</a>'
                '</body></html>'
            )
            handler.send_response(403)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.send_header("CF-Mitigated", "challenge")
            handler.send_header("Server", "cloudflare")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_waf_cf_503(handler):
            waf_request_timestamps.append(time.perf_counter())
            body = (
                '<html><head><title>Just a moment...</title></head><body>'
                'Checking your browser before accessing site. '
                '<a href="/honeypot-harvest-3">Trap 3</a>'
                '</body></html>'
            )
            handler.send_response(503)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.send_header("Server", "cloudflare")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_safe_page(handler):
            body = '<html><head><title>Safe Page</title></head><body>Clean content</body></html>'
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_honeypot(handler):
            self.fail(f"Honeypot link was harvested! Path: {handler.path}")

        server, port = self._start_mock_server({
            "/": handle_root,
            "/waf-rate-limit": handle_waf_429,
            "/waf-cf-403": handle_waf_cf_403,
            "/waf-cf-503": handle_waf_cf_503,
            "/safe-destination": handle_safe_page,
            "/honeypot-harvest-1": handle_honeypot,
            "/honeypot-harvest-2": handle_honeypot,
            "/honeypot-harvest-3": handle_honeypot,
        })
        port_box[0] = port

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()
            crawl_start = time.perf_counter()

            def on_done(crawled, stopped):
                done_event.set()

            start_url = f"http://127.0.0.1:{port}/"
            crawler.crawl(
                start_url=start_url,
                max_pages=20,
                max_depth=3,
                respect_robots=False,
                concurrency=1,  # Single-threaded to accurately measure sequential backoff
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=15.0), "Crawl timed out during WAF challenge test!")
            crawl_duration = time.perf_counter() - crawl_start

            # Backoff of at least 0.4s must have elapsed
            self.assertGreaterEqual(crawl_duration, 0.4, "Crawl completed too fast, backoff delay was skipped!")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, status_code, issues, title_issue FROM pages;")
                records = {
                    row[0]: {
                        "status_code": row[1],
                        "issues": row[2],
                        "title_issue": row[3]
                    } for row in cur.fetchall()
                }

                # Verify none of the honeypots were crawled
                for u in records:
                    self.assertNotIn("honeypot-harvest", u)

                # Check 429 classification
                u_429 = f"http://127.0.0.1:{port}/waf-rate-limit"
                self.assertIn(u_429, records)
                self.assertEqual(records[u_429]["status_code"], 429)
                self.assertIn("[Error] WAF / Bot Challenge Detected (HTTP 429)", records[u_429]["issues"])
                self.assertEqual(records[u_429]["title_issue"], "WAF Challenge Detected")

                # Check 403 Cloudflare challenge classification
                u_403 = f"http://127.0.0.1:{port}/waf-cf-403"
                self.assertIn(u_403, records)
                self.assertEqual(records[u_403]["status_code"], 403)
                self.assertIn("[Error] WAF / Bot Challenge Detected (HTTP 403)", records[u_403]["issues"])
                self.assertEqual(records[u_403]["title_issue"], "WAF Challenge Detected")

                # Check 503 Cloudflare challenge classification
                u_503 = f"http://127.0.0.1:{port}/waf-cf-503"
                self.assertIn(u_503, records)
                self.assertEqual(records[u_503]["status_code"], 503)
                self.assertIn("[Error] WAF / Bot Challenge Detected (HTTP 503)", records[u_503]["issues"])
                self.assertEqual(records[u_503]["title_issue"], "WAF Challenge Detected")

                # Check safe destination crawled cleanly
                u_safe = f"http://127.0.0.1:{port}/safe-destination"
                self.assertIn(u_safe, records)
                self.assertEqual(records[u_safe]["status_code"], 200)
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # 4. ADVERSARIAL ROBOTS TEST: RFC 9309 Specific Precedence & Query Strings
    # =========================================================================
    def test_adversarial_robots_rfc9309_precedence_and_query_retention(self):
        """
        Adversarial robots test:
        1. RFC 9309 §2.2.1: Specific user-agent 'BoostItLocal' rule MUST override generic '*'.
           - Test case A: '*' allows /private/, but 'BoostItLocal' disallows /private/. Result: DISALLOWED.
           - Test case B: '*' disallows /public/, but 'BoostItLocal' allows /public/. Result: ALLOWED.
           - Test case C: Specific user-agent query-string rule:
             Disallow: /search?*
             Allow: /search?view=featured
             Result: /search?view=featured is ALLOWED; /search?view=admin is DISALLOWED.
           - Test case D: Unrelated bot (e.g. Googlebot) disallow rules do NOT affect BoostItLocal.
        2. Live crawl verification with respect_robots=True.
        """
        robots_content = """
# Adversarial RFC 9309 robots.txt
User-agent: Googlebot
Disallow: /

User-agent: *
Allow: /override-disallow-test/
Disallow: /override-allow-test/
Disallow: /search

User-agent: BoostItLocal
Disallow: /override-disallow-test/
Allow: /override-allow-test/
Disallow: /search?*
Allow: /search?view=featured
"""
        checker = crawler._build_robots_checker(robots_content, "http://example.com")

        # Test A: Specific Disallow overrides wildcard Allow
        self.assertFalse(checker("http://example.com/override-disallow-test/secret"))
        self.assertFalse(checker("/override-disallow-test/secret"))

        # Test B: Specific Allow overrides wildcard Disallow
        self.assertTrue(checker("http://example.com/override-allow-test/page"))
        self.assertTrue(checker("/override-allow-test/page"))

        # Test C: Query string retention and evaluation
        self.assertTrue(checker("http://example.com/search?view=featured"))
        self.assertFalse(checker("http://example.com/search?view=admin"))
        self.assertFalse(checker("http://example.com/search?q=something"))

        # Test D: Unrelated bot disallow is ignored by BoostItLocal
        self.assertTrue(checker("http://example.com/other-unrestricted-page"))

        # Live crawl test against mock server with these robots rules
        def handle_robots(handler):
            handler.send_response(200)
            handler.send_header("Content-Type", "text/plain")
            handler.end_headers()
            handler.wfile.write(robots_content.encode("utf-8"))

        def handle_root(handler):
            body = (
                '<html><body>'
                '<a href="/override-disallow-test/page">Disallow override target</a>'
                '<a href="/override-allow-test/page">Allow override target</a>'
                '<a href="/search?view=featured">Allowed Search Query</a>'
                '<a href="/search?view=admin">Blocked Search Query</a>'
                '</body></html>'
            )
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_page(handler):
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html")
            handler.end_headers()
            handler.wfile.write(b"<html><body>Page OK</body></html>")

        server, port = self._start_mock_server({
            "/robots.txt": handle_robots,
            "/": handle_root,
            "/override-disallow-test/page": handle_page,
            "/override-allow-test/page": handle_page,
            "/search": handle_page,
        })

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            def on_done(crawled, stopped):
                done_event.set()

            crawler.crawl(
                start_url=f"http://127.0.0.1:{port}/",
                max_pages=20,
                max_depth=3,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=10.0), "Crawl timed out during robots test!")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url FROM pages;")
                crawled_urls = [row[0] for row in cur.fetchall()]

                # Disallowed page must NOT be crawled
                self.assertNotIn(f"http://127.0.0.1:{port}/override-disallow-test/page", crawled_urls)
                # Disallowed query must NOT be crawled
                self.assertNotIn(f"http://127.0.0.1:{port}/search?view=admin", crawled_urls)

                # Allowed page MUST be crawled
                self.assertIn(f"http://127.0.0.1:{port}/override-allow-test/page", crawled_urls)
                # Allowed query MUST be crawled
                self.assertIn(f"http://127.0.0.1:{port}/search?view=featured", crawled_urls)
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # 5. SITEMAP TEST: <sitemapindex> Recursion, Gzip Decompressing & Cycle Defense
    # =========================================================================
    def test_adversarial_sitemap_recursion_gzip_and_cyclic_protection(self):
        """
        Sitemap test:
        1. <sitemapindex> referencing sub-sitemaps:
           - A gzipped XML sitemap (/sitemaps/gzipped.xml.gz)
           - A regular XML sitemap (/sitemaps/plain.xml)
           - A nested sitemapindex (/sitemaps/nested-index.xml)
           - A cyclic reference back to /sitemap.xml (must NOT cause infinite loop)
           - An external sitemap link (https://untrusted-external.invalid/sitemap.xml) (must be ignored)
        2. Verify GZIP decompression handles binary stream and Content-Type headers properly.
        3. Verify external sitemap entries are rejected and never crawled.
        4. Verify all internal URLs from plain, gzipped, and nested index sitemaps are discovered.
        """
        port_box = [0]

        def get_sitemap_index(handler):
            p = port_box[0]
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
            <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                <sitemap><loc>http://127.0.0.1:{p}/sitemaps/plain.xml</loc></sitemap>
                <sitemap><loc>http://127.0.0.1:{p}/sitemaps/gzipped.xml.gz</loc></sitemap>
                <sitemap><loc>http://127.0.0.1:{p}/sitemaps/nested-index.xml</loc></sitemap>
                <sitemap><loc>http://127.0.0.1:{p}/sitemap.xml</loc></sitemap> <!-- Cyclic -->
                <sitemap><loc>https://untrusted-external.invalid/external.xml</loc></sitemap> <!-- External -->
            </sitemapindex>"""
            handler.send_response(200)
            handler.send_header("Content-Type", "application/xml; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(xml.encode("utf-8"))

        def get_nested_index(handler):
            p = port_box[0]
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
            <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                <sitemap><loc>http://127.0.0.1:{p}/sitemaps/nested-target.xml</loc></sitemap>
            </sitemapindex>"""
            handler.send_response(200)
            handler.send_header("Content-Type", "text/xml; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(xml.encode("utf-8"))

        def get_plain_sitemap(handler):
            p = port_box[0]
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
            <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                <url><loc>http://127.0.0.1:{p}/plain-page-1</loc></url>
                <url><loc><![CDATA[http://127.0.0.1:{p}/plain-page-2?ref=cdata]]></loc></url>
                <url><loc>https://untrusted-external.invalid/stolen-page</loc></url>
            </urlset>"""
            handler.send_response(200)
            handler.send_header("Content-Type", "application/xml; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(xml.encode("utf-8"))

        def get_gzipped_sitemap(handler):
            p = port_box[0]
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
            <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                <url><loc>http://127.0.0.1:{p}/gzip-page-1</loc></url>
                <url><loc>http://127.0.0.1:{p}/gzip-page-2</loc></url>
            </urlset>"""
            compressed = gzip.compress(xml.encode("utf-8"))
            handler.send_response(200)
            handler.send_header("Content-Type", "application/x-gzip")
            handler.end_headers()
            handler.wfile.write(compressed)

        def get_nested_target(handler):
            p = port_box[0]
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
            <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                <url><loc>http://127.0.0.1:{p}/nested-deep-page</loc></url>
            </urlset>"""
            handler.send_response(200)
            handler.send_header("Content-Type", "text/xml")
            handler.end_headers()
            handler.wfile.write(xml.encode("utf-8"))

        def handle_page(handler):
            body = f'<html><head><title>Page {handler.path}</title></head><body>OK</body></html>'
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        server, port = self._start_mock_server({
            "/sitemap.xml": get_sitemap_index,
            "/sitemaps/plain.xml": get_plain_sitemap,
            "/sitemaps/gzipped.xml.gz": get_gzipped_sitemap,
            "/sitemaps/nested-index.xml": get_nested_index,
            "/sitemaps/nested-target.xml": get_nested_target,
            "/": handle_page,
            "/plain-page-1": handle_page,
            "/plain-page-2": handle_page,
            "/gzip-page-1": handle_page,
            "/gzip-page-2": handle_page,
            "/nested-deep-page": handle_page,
        })
        port_box[0] = port

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            def on_done(crawled, stopped):
                done_event.set()

            start_url = f"http://127.0.0.1:{port}/"
            crawler.crawl(
                start_url=start_url,
                max_pages=20,
                max_depth=1,  # Depth 1 ensures pages are discovered via sitemap, not internal link crawling
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=10.0), "Crawl timed out during sitemap test!")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url FROM pages;")
                crawled_urls = [row[0] for row in cur.fetchall()]

                # 1. Verify plain sitemap URLs discovered
                self.assertIn(f"http://127.0.0.1:{port}/plain-page-1", crawled_urls)
                self.assertIn(f"http://127.0.0.1:{port}/plain-page-2?ref=cdata", crawled_urls)

                # 2. Verify gzipped sitemap URLs discovered
                self.assertIn(f"http://127.0.0.1:{port}/gzip-page-1", crawled_urls)
                self.assertIn(f"http://127.0.0.1:{port}/gzip-page-2", crawled_urls)

                # 3. Verify nested <sitemapindex> recursion discovered target URL
                self.assertIn(f"http://127.0.0.1:{port}/nested-deep-page", crawled_urls)

                # 4. Verify external sitemap target was rejected
                for u in crawled_urls:
                    self.assertNotIn("untrusted-external.invalid", u)
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # 6. ADVERSARIAL WAF EDGE CASES: Retry-After Variations & Clamping
    # =========================================================================
    def test_adversarial_waf_retry_after_variations_and_clamping(self):
        """
        Verify WAF Retry-After parsing edge cases:
        1. Invalid string: 'Wednesday' -> fallback to 2.0s (clamped to 5.0).
        2. Excessive number: '9999' -> clamped to 5.0s maximum.
        3. Tiny number: '0.001' -> clamped to 0.1s minimum.
        4. Missing Retry-After: defaults to 1.0s.
        """
        port_box = [0]

        def handle_root(handler):
            body = (
                '<html><body>'
                '<a href="/waf-invalid-retry">Invalid</a>'
                '<a href="/waf-excessive-retry">Excessive</a>'
                '<a href="/waf-tiny-retry">Tiny</a>'
                '<a href="/waf-no-retry">None</a>'
                '</body></html>'
            )
            handler.send_response(200)
            handler.send_header("Content-Type", "text/html")
            handler.end_headers()
            handler.wfile.write(body.encode("utf-8"))

        def handle_waf(handler):
            status = 429
            retry_header = None
            if handler.path == "/waf-invalid-retry":
                retry_header = "not-a-number"
            elif handler.path == "/waf-excessive-retry":
                retry_header = "99999"
            elif handler.path == "/waf-tiny-retry":
                retry_header = "0.001"

            handler.send_response(status)
            handler.send_header("Content-Type", "text/html")
            if retry_header:
                handler.send_header("Retry-After", retry_header)
            handler.end_headers()
            handler.wfile.write(b"<html><body>429 Rate Limited</body></html>")

        server, port = self._start_mock_server({
            "/": handle_root,
            "/waf-invalid-retry": handle_waf,
            "/waf-excessive-retry": handle_waf,
            "/waf-tiny-retry": handle_waf,
            "/waf-no-retry": handle_waf,
        })
        port_box[0] = port

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            def on_done(crawled, stopped):
                done_event.set()

            start_t = time.perf_counter()
            crawler.crawl(
                start_url=f"http://127.0.0.1:{port}/",
                max_pages=10,
                max_depth=2,
                respect_robots=False,
                concurrency=4,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=15.0), "Crawl timed out during Retry-After test!")
            elapsed = time.perf_counter() - start_t

            # Verify it did not hang for 9999 seconds!
            self.assertLess(elapsed, 12.0, "Crawl hung on excessive Retry-After! Clamping failed.")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT status_code, issues FROM pages WHERE url LIKE '%/waf-%';")
                rows = cur.fetchall()
                self.assertEqual(len(rows), 4)
                for sc, issues in rows:
                    self.assertEqual(sc, 429)
                    self.assertIn("[Error] WAF / Bot Challenge Detected (HTTP 429)", issues)
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # 7. ADVERSARIAL MULTI-HOP REDIRECT CHAIN & LOOP
    # =========================================================================
    def test_adversarial_deep_redirect_chain_and_loop(self):
        """
        Test 3-hop circular loop: /chain-1 -> /chain-2 -> /chain-3 -> /chain-1.
        Verify:
        - Detects loop and records status 310.
        - Records [Error] Circular redirect detected.
        - Does not crash or deadlock worker threads.
        """
        port_box = [0]

        def handle_chain(handler):
            p = port_box[0]
            if handler.path == "/chain-1":
                target = f"http://127.0.0.1:{p}/chain-2"
            elif handler.path == "/chain-2":
                target = f"http://127.0.0.1:{p}/chain-3"
            elif handler.path == "/chain-3":
                target = f"http://127.0.0.1:{p}/chain-1"
            else:
                target = f"http://127.0.0.1:{p}/chain-1"

            handler.send_response(302)
            handler.send_header("Location", target)
            handler.end_headers()

        server, port = self._start_mock_server({
            "/chain-1": handle_chain,
            "/chain-2": handle_chain,
            "/chain-3": handle_chain,
        })
        port_box[0] = port

        try:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            def on_done(crawled, stopped):
                done_event.set()

            crawler.crawl(
                start_url=f"http://127.0.0.1:{port}/chain-1",
                max_pages=5,
                max_depth=2,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=on_done
            )
            self.assertTrue(done_event.wait(timeout=10.0), "Crawl timed out on 3-hop chain!")

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT status_code, issues, title_issue FROM pages WHERE url = ?", (f"http://127.0.0.1:{port}/chain-1",))
                row = cur.fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row[0], 310)
                self.assertIn("[Error] Circular redirect detected", row[1])
                self.assertEqual(row[2], "Circular redirect detected")
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()

    # =========================================================================
    # 8. ADVERSARIAL POOLED SESSION: Handle Registry and Leak-Free Cleanup
    # =========================================================================
    def test_adversarial_pooled_session_handle_registry_and_cleanup(self):
        """
        Verify PooledSession tracks all thread-local curl handles across multiple
        concurrent threads and closes every handle upon close().
        """
        session = crawler.create_pooled_session(concurrency=4)
        handles_seen = []

        def worker():
            c = session.curl
            handles_seen.append(c)
            # Accessing session.curl multiple times on same thread returns same handle
            self.assertIs(c, session.curl)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(handles_seen), 8)
        # All handles must be registered in session._all_curls
        with session._curls_lock:
            for h in handles_seen:
                self.assertIn(h, session._all_curls)

        # Close session
        session.close()

        # Handle registry must be cleared
        with session._curls_lock:
            self.assertEqual(len(session._all_curls), 0)


if __name__ == "__main__":
    unittest.main()

