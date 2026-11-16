#!/usr/bin/env python3
"""
===============================================================================
Boost It Local - Automated Standalone End-to-End (E2E) Crawler Test Suite
===============================================================================
File: test_crawler_e2e.py
Purpose: Automated E2E verification test harness and CLI runner for the
         Boost It Local web crawler, HTML auditor, SQLite storage engine,
         and UI progress event pipeline.

Capabilities:
1. Multi-scenario mock HTTP server with synthetic routes covering:
   - Clean 200 OK HTML pages with metadata, headings, schema, and Open Graph.
   - RFC 9309 robots.txt exclusion, allow rules, and sitemap discovery.
   - XML sitemap urlset discovery and bounded intake.
   - 301 and 302 HTTP redirects and multi-hop redirect chains.
   - 404 Not Found and 500 Internal Server Error status codes.
   - Images with alt, images missing alt, and overweight image assets (>200KB).
   - Heading hierarchy defects (no H1, multiple H1s).
   - Meta tag defects (missing title, short title, long title, missing description).
   - Canonical links (self-referencing and canonicalized).
   - Meta robots and HTTP X-Robots-Tag noindex directives.
   - JSON-LD structured data (single, list-based, and @graph schemas).
   - Thin content / low word count detection.
   - Gzip compressed content handling.
2. Complete E2E integration test cases (via unittest).
3. Live CLI simulation mode for interactive manual or automated verification.
4. Clean zero-exception, zero-hang guarantee with strict timeout safeguards.
===============================================================================
"""

import sys
import os
import time
import gzip
import queue
import sqlite3
import argparse
import unittest
import threading
from urllib.parse import urlparse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# Import application core modules
import crawler
import auditor
import database
import exporter
import main


# =============================================================================
# 1. Mock HTTP Test Server
# =============================================================================

class MockSEOTestHandler(BaseHTTPRequestHandler):
    """
    Synthetic HTTP Request Handler providing realistic SEO test vectors.
    """

    def log_message(self, format, *args):
        # Suppress noisy HTTP request logging in test outputs
        pass

    def do_GET(self):
        port = self.server.server_address[1]
        base_url = f"http://127.0.0.1:{port}"
        path = self.path

        # ---------------------------------------------------------------------
        # 1. Robots.txt & Sitemap
        # ---------------------------------------------------------------------
        if path == "/robots.txt":
            content = f"""User-agent: *
Disallow: /admin/
Disallow: /private/
Allow: /private/open
Sitemap: {base_url}/sitemap.xml
"""
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(content.encode("utf-8"))
            return

        elif path == "/sitemap.xml":
            content = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url><loc>{base_url}/</loc></url>
    <url><loc>{base_url}/about</loc></url>
    <url><loc>{base_url}/services</loc></url>
    <url><loc>{base_url}/sitemap-exclusive</loc></url>
</urlset>
"""
            self.send_response(200)
            self.send_header("Content-Type", "application/xml; charset=utf-8")
            self.end_headers()
            self.wfile.write(content.encode("utf-8"))
            return

        # ---------------------------------------------------------------------
        # 2. Homepage (Root) - Fully Optimised Sample
        # ---------------------------------------------------------------------
        elif path == "/" or path == "/index.html":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Boost It Local - High Performance Desktop SEO Audit Tool</title>
    <meta name="description" content="Boost It Local is a robust Python and Tkinter desktop SEO crawler and on-page technical auditor for digital marketing professionals.">
    <link rel="canonical" href="{base_url}/">
    <meta property="og:title" content="Boost It Local Desktop SEO">
    <meta property="og:description" content="Local desktop SEO audit solution.">
    <meta property="og:image" content="{base_url}/images/og-banner.png">
    <script type="application/ld+json">
    {{
        "@context": "https://schema.org",
        "@graph": [
            {{
                "@type": "WebSite",
                "name": "Boost It Local",
                "url": "{base_url}/"
            }},
            {{
                "@type": "SoftwareApplication",
                "name": "Boost It Local SEO Spider",
                "operatingSystem": "Windows"
            }}
        ]
    }}
    </script>
</head>
<body>
    <header>
        <nav>
            <a href="{base_url}/">Home</a>
            <a href="{base_url}/about">About Us</a>
            <a href="{base_url}/services">Services</a>
            <a href="{base_url}/issues/missing-meta">Missing Meta Page</a>
            <a href="{base_url}/issues/headings">Bad Headings</a>
            <a href="{base_url}/issues/images">Image Issues</a>
            <a href="{base_url}/issues/thin-content">Thin Content</a>
            <a href="{base_url}/redirect-301">301 Redirect</a>
            <a href="{base_url}/redirect-302">302 Redirect</a>
            <a href="{base_url}/chain/step1">Redirect Chain</a>
            <a href="{base_url}/noindex-page">Noindex Page</a>
            <a href="{base_url}/canonical-source">Canonicalized Page</a>
            <a href="{base_url}/complex-schema">Complex Schema</a>
            <a href="{base_url}/compressed-page">Gzip Page</a>
            <a href="{base_url}/broken-link">Broken 404 Link</a>
            <a href="{base_url}/server-error">500 Server Error</a>
            <a href="{base_url}/admin/secret">Disallowed Admin</a>
            <a href="{base_url}/private/open">Allowed Subpath</a>
            <a href="https://external-example.org/resource" rel="nofollow">External Link</a>
        </nav>
    </header>
    <main>
        <h1>Desktop SEO Crawler and Auditor</h1>
        <h2>Comprehensive Technical SEO Diagnostics</h2>
        <p>Boost It Local crawls websites at lightning speed, auditing on-page metadata, response times, heading structures, image assets, internal link graphs, and structured data schemas with precision.</p>
        <img src="{base_url}/images/normal-image.png" alt="Boost It Local Application Logo">
        <h3>Reliable Local SQLite Database Layer</h3>
        <p>Every page audited is immediately saved in a high-concurrency WAL-mode SQLite database with zero cross-thread blocking and zero dropped records.</p>
    </main>
    <footer>
        <p>&copy; 2026 Boost It Local Inc.</p>
    </footer>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        # ---------------------------------------------------------------------
        # 3. Healthy Subpages
        # ---------------------------------------------------------------------
        elif path == "/about":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>About Boost It Local - Technical SEO Auditing Team</title>
    <meta name="description" content="Learn more about the engineering team behind the Boost It Local desktop SEO crawler and our mission to simplify SEO audits.">
    <link rel="canonical" href="{base_url}/about">
</head>
<body>
    <h1>About Our SEO Engineering Team</h1>
    <h2>Dedicated to Accurate Audits</h2>
    <p>We build robust desktop tools designed to handle enterprise websites with thousands of pages cleanly, reliably, and without crashing.</p>
    <a href="{base_url}/">Back to Home</a>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/services":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>SEO Services & Technical Diagnostic Solutions</title>
    <meta name="description" content="Discover our automated SEO auditing services, keyword optimization tools, and local business citation diagnostics.">
    <link rel="canonical" href="{base_url}/services">
</head>
<body>
    <h1>Our SEO Diagnostic Services</h1>
    <h2>On-Page SEO Auditing</h2>
    <p>Comprehensive inspection of title tags, meta descriptions, headings, images, and canonicals.</p>
    <h2>Schema Validation</h2>
    <p>Validating LocalBusiness, Product, Organization, and Article structured data.</p>
    <a href="{base_url}/about">Learn More About Us</a>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/sitemap-exclusive":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Sitemap Discovered Page - Bounded Crawler Intake</title>
    <meta name="description" content="This page is only linked inside sitemap.xml to verify crawler sitemap discovery.">
    <link rel="canonical" href="{base_url}/sitemap-exclusive">
</head>
<body>
    <h1>Sitemap Discovered Page</h1>
    <p>This verifies that the crawler preloads and audits URLs discovered in XML sitemaps.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/private/open":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Explicitly Allowed Subpath In Robots.txt</title>
    <meta name="description" content="This subpath is allowed by an explicit Allow directive despite /private/ being disallowed.">
</head>
<body>
    <h1>Allowed Subpath</h1>
    <p>RFC 9309 longest-match precedence allows this URL.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/compressed-page":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <title>Gzip Compressed Technical SEO Page</title>
    <meta name="description" content="This page is served with genuine gzip Content-Encoding to verify crawler decompression.">
</head>
<body>
    <h1>Gzip Compressed Page</h1>
    <p>Testing HTTP compression decoding in crawler session.</p>
</body>
</html>"""
            compressed = gzip.compress(html.encode("utf-8"))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(compressed)))
            self.end_headers()
            self.wfile.write(compressed)
            return

        # ---------------------------------------------------------------------
        # 4. SEO Issue Scenarios (Defects)
        # ---------------------------------------------------------------------
        elif path == "/issues/missing-meta":
            html = """<!DOCTYPE html>
<html>
<head>
    <!-- Missing title and missing meta description -->
</head>
<body>
    <h1>Page With Missing Meta Tags</h1>
    <p>This page intentionally omits title and description tags to test audit issue reporting.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/issues/headings":
            html = """<!DOCTYPE html>
<html lang="en">
<head>
    <title>Multiple H1 Headings Test Page</title>
    <meta name="description" content="Testing multiple H1 tags on a single webpage to verify warning generation.">
</head>
<body>
    <h1>First Heading One</h1>
    <h1>Second Heading One Conflict</h1>
    <h2>Subheading H2</h2>
    <h3>Subheading H3</h3>
    <p>Testing multiple H1 heading tags.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/issues/images":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <title>Image Assets Audit Test Page</title>
    <meta name="description" content="Testing missing image alt attributes and large image file detection.">
</head>
<body>
    <h1>Image SEO Audit Verification</h1>
    <img src="{base_url}/images/missing-alt.png">
    <img src="{base_url}/images/large-image.png" alt="Large Heavy Asset">
    <p>Images tested for alt attributes and size limits.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/issues/thin-content":
            html = """<!DOCTYPE html>
<html lang="en">
<head>
    <title>Thin Content Page Sample</title>
    <meta name="description" content="Thin content test page with low word count.">
</head>
<body>
    <h1>Thin Content</h1>
    <p>Short page with very few words.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        # ---------------------------------------------------------------------
        # 5. Redirects & Chains
        # ---------------------------------------------------------------------
        elif path == "/redirect-301":
            self.send_response(301)
            self.send_header("Location", f"{base_url}/about")
            self.end_headers()
            return

        elif path == "/redirect-302":
            self.send_response(302)
            self.send_header("Location", f"{base_url}/services")
            self.end_headers()
            return

        elif path == "/chain/step1":
            self.send_response(301)
            self.send_header("Location", f"{base_url}/chain/step2")
            self.end_headers()
            return

        elif path == "/chain/step2":
            self.send_response(301)
            self.send_header("Location", f"{base_url}/chain/step3")
            self.end_headers()
            return

        elif path == "/chain/step3":
            self.send_response(301)
            self.send_header("Location", f"{base_url}/about")
            self.end_headers()
            return

        # ---------------------------------------------------------------------
        # 6. Technical SEO Directives (Noindex, Canonicals, Schemas)
        # ---------------------------------------------------------------------
        elif path == "/noindex-page":
            html = """<!DOCTYPE html>
<html lang="en">
<head>
    <title>Noindex Test Page</title>
    <meta name="description" content="This page contains noindex robots directives.">
    <meta name="robots" content="noindex, nofollow">
</head>
<body>
    <h1>Noindex Technical Test</h1>
    <p>Testing detection of meta robots noindex and X-Robots-Tag.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("X-Robots-Tag", "noindex")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/canonical-source":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <title>Canonical Source Page</title>
    <meta name="description" content="Page canonicalizing to the about page.">
    <link rel="canonical" href="{base_url}/about">
</head>
<body>
    <h1>Canonicalized Page</h1>
    <p>Testing non-self-referencing canonical detection.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/complex-schema":
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <title>Complex Schema Testing Page</title>
    <meta name="description" content="Page containing nested @graph JSON-LD and list-based structured data schemas.">
    <script type="application/ld+json">
    [
        {{
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": "Boost It Local",
            "url": "{base_url}/"
        }},
        {{
            "@context": "https://schema.org",
            "@type": "LocalBusiness",
            "name": "Boost It Local HQ",
            "telephone": "+1-800-555-0199"
        }}
    ]
    </script>
    <script type="application/ld+json">
    {{
        "@context": "https://schema.org",
        "@graph": [
            {{
                "@type": "Article",
                "headline": "Advanced Technical SEO Auditing",
                "datePublished": "2026-08-31"
            }}
        ]
    }}
    </script>
</head>
<body>
    <h1>Complex Schema Validation</h1>
    <p>Structured data includes Organization, LocalBusiness, and Article schemas.</p>
</body>
</html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        # ---------------------------------------------------------------------
        # 7. Disallowed & Error Routes
        # ---------------------------------------------------------------------
        elif path == "/admin/secret":
            html = """<!DOCTYPE html>
<html><body><h1>Admin Secret Portal</h1><p>Should not be crawled!</p></body></html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        elif path == "/broken-link":
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<!DOCTYPE html><html><body><h1>404 Not Found</h1></body></html>")
            return

        elif path == "/server-error":
            self.send_response(500)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<!DOCTYPE html><html><body><h1>500 Internal Server Error</h1></body></html>")
            return

        # ---------------------------------------------------------------------
        # 8. Slow / Infinite Queue Route for Cancellation Testing
        # ---------------------------------------------------------------------
        elif path.startswith("/slow-crawl/"):
            time.sleep(0.05)
            idx = int(path.split("/")[-1])
            next_links = "".join(f'<a href="{base_url}/slow-crawl/{idx*10 + i}">Link {i}</a>' for i in range(1, 5))
            html = f"""<!DOCTYPE html><html><head><title>Slow Page {idx}</title></head><body><h1>Slow Page {idx}</h1>{next_links}</body></html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        # ---------------------------------------------------------------------
        # 9. Image Assets (Binary Responses)
        # ---------------------------------------------------------------------
        elif path == "/images/normal-image.png" or path == "/images/missing-alt.png" or path == "/images/og-banner.png":
            dummy_png = b"\x89PNG\r\n\x1a\n" + (b"\x00" * 5120)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(dummy_png)))
            self.end_headers()
            self.wfile.write(dummy_png)
            return

        elif path == "/images/large-image.png":
            large_png = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (250 * 1024))
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(large_png)))
            self.end_headers()
            self.wfile.write(large_png)
            return

        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")


class MockServerContext:
    """
    Context manager to safely start and stop the mock HTTP test server.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 0):
        self.host = host
        self.port = port
        self.server = None
        self.thread = None

    def __enter__(self):
        self.server = ThreadingHTTPServer((self.host, self.port), MockSEOTestHandler)
        self.port = self.server.server_address[1]
        self.base_url = f"http://{self.host}:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


# =============================================================================
# 2. Automated E2E Test Suite (Unittest)
# =============================================================================

class TestCrawlerE2ESuite(unittest.TestCase):
    """
    Automated End-to-End Test Suite verifying the full crawling and auditing lifecycle.
    """

    test_db = "e2e_test_session.db"
    test_duckdb = "e2e_test_session.duckdb"
    test_csv = "e2e_export_output.csv"
    test_log = "e2e_test_access.log"

    def setUp(self):
        self._cleanup_files()

    def tearDown(self):
        self._cleanup_files()

    def _cleanup_files(self):
        for f in [self.test_db, self.test_duckdb, self.test_csv, self.test_log,
                  f"{self.test_db}-wal", f"{self.test_db}-shm",
                  f"{self.test_duckdb}.wal"]:
            if os.path.exists(f):
                try:
                    os.remove(f)
                except OSError:
                    pass

    def test_01_full_crawl_mock_site_completes_cleanly(self):
        """
        Test 1: Full crawl against mock server completes without unhandled exceptions or hangs.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()
            crawl_stats = {}

            def on_done(crawled, stopped):
                crawl_stats["crawled"] = crawled
                crawl_stats["stopped"] = stopped
                done_event.set()

            # Launch crawl
            start_url = f"{mock.base_url}/"
            crawler.crawl(
                start_url=start_url,
                max_pages=50,
                max_depth=5,
                respect_robots=True,
                concurrency=4,
                db_engine=db,
                ui_queue=ui_q,
                on_done=on_done
            )

            # Await completion with safe timeout
            completed = done_event.wait(timeout=15.0)
            self.assertTrue(completed, "E2E Crawl timed out before completion!")
            self.assertFalse(crawl_stats["stopped"], "Crawl should have completed naturally, not stopped.")
            self.assertGreaterEqual(crawl_stats["crawled"], 10, f"Expected >= 10 crawled pages, got {crawl_stats['crawled']}")

            # Verify SQLite records
            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM pages;")
                page_count = cur.fetchone()[0]
                self.assertEqual(page_count, crawl_stats["crawled"])

                cur.execute("SELECT COUNT(*) FROM link_edges;")
                link_count = cur.fetchone()[0]
                self.assertGreater(link_count, 0, "Expected link edges to be saved in database.")

                cur.execute("SELECT COUNT(*) FROM image_assets;")
                image_count = cur.fetchone()[0]
                self.assertGreater(image_count, 0, "Expected image assets to be saved in database.")
            finally:
                conn.close()

    def test_02_robots_exclusion_and_allow_overrides(self):
        """
        Test 2: Verify robots.txt Disallow and Allow directives are strictly respected.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"{mock.base_url}/",
                max_pages=50,
                max_depth=5,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=ui_q,
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=15.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url FROM pages;")
                urls = [r[0] for r in cur.fetchall()]

                # Disallowed URL /admin/secret MUST NOT be crawled
                disallowed = any("/admin/secret" in u for u in urls)
                self.assertFalse(disallowed, "Disallowed path /admin/secret was erroneously crawled!")

                # Allowed subpath /private/open MUST be crawled
                allowed = any("/private/open" in u for u in urls)
                self.assertTrue(allowed, "Allowed subpath /private/open should have been crawled.")
            finally:
                conn.close()

    def test_03_sitemap_exclusive_url_discovery(self):
        """
        Test 3: Verify URLs present only in XML sitemaps are discovered and crawled.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"{mock.base_url}/",
                max_pages=50,
                max_depth=5,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=ui_q,
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=15.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url FROM pages WHERE url LIKE '%/sitemap-exclusive%';")
                row = cur.fetchone()
                self.assertIsNotNone(row, "URL listed exclusively in sitemap.xml was not discovered.")
            finally:
                conn.close()

    def test_04_redirect_tracking_and_chain_resolution(self):
        """
        Test 4: Verify 301/302 redirects and multi-hop chains resolve to destination.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"{mock.base_url}/redirect-301",
                max_pages=10,
                max_depth=3,
                respect_robots=False,
                concurrency=2,
                db_engine=db,
                ui_queue=ui_q,
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=15.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT url, redirect_url FROM pages WHERE url LIKE '%/redirect-301%';")
                row = cur.fetchone()
                self.assertIsNotNone(row)
                self.assertTrue(row[1].endswith("/about"), f"Expected redirect_url to end with /about, got {row[1]}")
            finally:
                conn.close()

    def test_05_error_status_handling_404_and_500(self):
        """
        Test 5: Verify 404 Not Found and 500 Server Error pages are recorded without crashing.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"{mock.base_url}/",
                max_pages=50,
                max_depth=5,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=ui_q,
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=15.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()
                cur.execute("SELECT status_code, issues FROM pages WHERE url LIKE '%/broken-link%';")
                row_404 = cur.fetchone()
                self.assertIsNotNone(row_404)
                self.assertEqual(row_404[0], 404)
                self.assertIn("[Error] HTTP 404", row_404[1])

                cur.execute("SELECT status_code, issues FROM pages WHERE url LIKE '%/server-error%';")
                row_500 = cur.fetchone()
                self.assertIsNotNone(row_500)
                self.assertEqual(row_500[0], 500)
                self.assertIn("[Error] HTTP 500", row_500[1])
            finally:
                conn.close()

    def test_06_technical_seo_checks_indexability_canonical_schema(self):
        """
        Test 6: Verify noindex detection, canonical classification, and complex JSON-LD schemas.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"{mock.base_url}/",
                max_pages=50,
                max_depth=5,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=ui_q,
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=15.0))

            conn = sqlite3.connect(self.test_db)
            try:
                cur = conn.cursor()

                # Verify Noindex Page
                cur.execute("SELECT is_indexable, x_robots_tag, meta_robots FROM pages WHERE url LIKE '%/noindex-page%';")
                row_noindex = cur.fetchone()
                self.assertIsNotNone(row_noindex)
                self.assertEqual(row_noindex[0], 0, "Page with noindex should have is_indexable=0")
                self.assertIn("noindex", row_noindex[1].lower())

                # Verify Canonicalized Page
                cur.execute("SELECT canonical, canonical_status FROM pages WHERE url LIKE '%/canonical-source%';")
                row_canon = cur.fetchone()
                self.assertIsNotNone(row_canon)
                self.assertEqual(row_canon[1], "Canonicalized")
                self.assertTrue(row_canon[0].endswith("/about"))

                # Verify Complex Schema Page
                cur.execute("SELECT has_schema, schema_types FROM pages WHERE url LIKE '%/complex-schema%';")
                row_schema = cur.fetchone()
                self.assertIsNotNone(row_schema)
                self.assertEqual(row_schema[0], 1)
                self.assertIn("Organization", row_schema[1])
                self.assertIn("LocalBusiness", row_schema[1])
                self.assertIn("Article", row_schema[1])
            finally:
                conn.close()

    def test_07_ui_queue_event_stream_integrity(self):
        """
        Test 7: Verify UI queue receives continuous valid PAGE_AUDITED events without UI freezing.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()
            received_events = []

            crawler.crawl(
                start_url=f"{mock.base_url}/",
                max_pages=15,
                max_depth=3,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=ui_q,
                on_done=lambda c, s: done_event.set()
            )

            # Drain queue while crawl is running
            while not done_event.is_set() or not ui_q.empty():
                try:
                    ev = ui_q.get(timeout=0.1)
                    received_events.append(ev)
                except queue.Empty:
                    pass

            self.assertGreaterEqual(len(received_events), 5)
            for ev in received_events:
                self.assertEqual(ev.get("type"), "PAGE_AUDITED")
                self.assertIn("url", ev)
                self.assertIn("status_code", ev)
                self.assertIn("crawled", ev)
                self.assertIn("queued", ev)
                self.assertIn("issues", ev)

    def test_08_crawler_stop_cancellation(self):
        """
        Test 8: Verify stop_crawl() immediately terminates crawling cleanly.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()
            crawl_stats = {}

            def on_done(crawled, stopped):
                crawl_stats["crawled"] = crawled
                crawl_stats["stopped"] = stopped
                done_event.set()

            # Start slow crawl with deep dynamic branching
            crawler.crawl(
                start_url=f"{mock.base_url}/slow-crawl/1",
                max_pages=500,
                max_depth=10,
                respect_robots=False,
                concurrency=1,
                db_engine=db,
                ui_queue=ui_q,
                on_done=on_done
            )

            # Wait briefly while crawler is active then trigger stop
            time.sleep(0.15)
            crawler.stop_crawl()

            completed = done_event.wait(timeout=10.0)
            self.assertTrue(completed, "stop_crawl failed to terminate worker thread in time.")
            self.assertTrue(crawl_stats.get("stopped"), "Expected stopped flag to be True.")

    def test_09_database_all_tab_query_filters(self):
        """
        Test 9: Verify SQL query filters across all 11 UI tabs execute cleanly without SQL errors.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"{mock.base_url}/",
                max_pages=50,
                max_depth=5,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=ui_q,
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=15.0))

            conn = sqlite3.connect(self.test_db)
            try:
                conn.execute("PRAGMA busy_timeout = 5000;")
                cur = conn.cursor()

                queries = [
                    ("All Pages", "SELECT id, url, status_code, title, title_length, meta_description_length, h1_count, word_count, issue_count FROM pages ORDER BY id DESC;"),
                    ("Issues Only", "SELECT id, url, status_code, issue_count, issues FROM pages WHERE issue_count > 0 ORDER BY id DESC;"),
                    ("Errors", "SELECT id, url, status_code, issues FROM pages WHERE (status_code >= 400 OR status_code == 0 OR issues LIKE '%[Error]%') ORDER BY id DESC;"),
                    ("Warnings", "SELECT id, url, status_code, issues FROM pages WHERE issues LIKE '%[Warning]%' ORDER BY id DESC;"),
                    ("Notices", "SELECT id, url, status_code, issues FROM pages WHERE issues LIKE '%[Notice]%' ORDER BY id DESC;"),
                    ("Meta", "SELECT id, url, title, title_length, title_issue, meta_description_length, meta_description_issue, og_title FROM pages WHERE (title_issue != '' OR meta_description_issue != '') ORDER BY id DESC;"),
                    ("Headings", "SELECT id, url, h1_count, h1_text, h2_count, h3_count, heading_issue FROM pages WHERE (heading_issue != '' OR h1_count != 1) ORDER BY id DESC;"),
                    ("Images", "SELECT i.id, p.url, i.image_url, i.alt_text, i.size_bytes, i.issue FROM image_assets i JOIN pages p ON i.source_page_id = p.id ORDER BY i.id DESC;"),
                    ("Links", "SELECT id, url, status_code, redirect_url FROM pages WHERE (redirect_url != '' OR status_code >= 300) ORDER BY id DESC;"),
                    ("Internal Links", "SELECT l.id, p.url AS source_url, l.target_url, l.anchor_text, l.rel FROM link_edges l JOIN pages p ON l.source_page_id = p.id WHERE l.is_internal = 1 ORDER BY l.id DESC;"),
                    ("Technical", "SELECT id, url, canonical, canonical_status, is_indexable, x_robots_tag, meta_robots, has_schema, schema_types FROM pages WHERE (is_indexable = 0 OR has_schema = 0 OR canonical_status != 'Self-Referencing' OR x_robots_tag != '' OR meta_robots != '') ORDER BY id DESC;"),
                ]

                for name, q in queries:
                    cur.execute(q)
                    rows = cur.fetchall()
                    self.assertIsInstance(rows, list, f"Query for tab {name} failed to return rows.")
            finally:
                conn.close()

    def test_10_csv_exporter_integrity(self):
        """
        Test 10: Verify CSV exporter produces a valid non-empty file with correct columns.
        """
        with MockServerContext() as mock:
            db = database.SqliteStorageEngine(self.test_db, reset=True)
            done_event = threading.Event()

            crawler.crawl(
                start_url=f"{mock.base_url}/",
                max_pages=20,
                max_depth=3,
                respect_robots=True,
                concurrency=2,
                db_engine=db,
                ui_queue=queue.Queue(),
                on_done=lambda c, s: done_event.set()
            )
            self.assertTrue(done_event.wait(timeout=15.0))

            exporter.export_to_csv(self.test_db, self.test_csv)
            self.assertTrue(os.path.exists(self.test_csv), "CSV export file was not created.")
            self.assertGreater(os.path.getsize(self.test_csv), 100, "CSV export file is unexpectedly empty.")

    def test_11_duckdb_storage_engine_and_crawler_pipeline(self):
        """
        Test 11: Full crawl using DuckDBStorageEngine, validating MVCC concurrency,
        DuckDBCursorWrapper sqlite3.Row compatibility, and vectorized get_badge_counts.
        """
        with MockServerContext() as mock:
            db = database.DuckDBStorageEngine(self.test_duckdb, reset=True)
            ui_q = queue.Queue()
            done_event = threading.Event()
            crawl_stats = {}

            def on_done(crawled, stopped):
                crawl_stats["crawled"] = crawled
                crawl_stats["stopped"] = stopped
                done_event.set()

            crawler.crawl(
                start_url=f"{mock.base_url}/",
                max_pages=20,
                max_depth=3,
                respect_robots=True,
                concurrency=4,
                db_engine=db,
                ui_queue=ui_q,
                on_done=on_done
            )

            self.assertTrue(done_event.wait(timeout=10.0), "DuckDB crawl timed out.")
            self.assertGreater(crawl_stats.get("crawled", 0), 5, "Fewer pages crawled than expected in DuckDB.")

            # Test DuckDB connection wrapper and cursor wrapper
            conn = db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT url, title, status_code, is_indexable FROM pages WHERE status_code = 200")
            rows = cur.fetchall()
            self.assertGreater(len(rows), 0, "No pages returned from DuckDB.")

            # Test sqlite3.Row semantics (dict conversion, index access, key access)
            first_row = rows[0]
            self.assertIn("url", first_row)
            self.assertTrue(str(first_row["url"]).startswith("http"))
            self.assertEqual(first_row[2], 200)
            self.assertIsInstance(dict(first_row), dict)

            # Test vectorized badge counts
            badges = db.get_badge_counts()
            self.assertIn("All Pages", badges)
            self.assertGreater(badges["All Pages"], 0)

            # Test export to CSV with DuckDB
            exporter.export_to_csv(self.test_duckdb, self.test_csv)
            self.assertTrue(os.path.exists(self.test_csv))
            self.assertGreater(os.path.getsize(self.test_csv), 50)

            db.close()

    def test_12_server_log_ingestion_and_kpi_metrics(self):
        """
        Test 12: High-speed server log ingestion with Apache/Nginx combined format,
        verifying Googlebot classification, KPI calculation, and schema integrity.
        """
        log_content = [
            '66.249.66.1 - - [04/Sep/2026:08:15:32 +0000] "GET /orphan-url-1 HTTP/1.1" 200 4210 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"',
            '66.249.66.2 - - [04/Sep/2026:08:15:33 +0000] "GET /orphan-url-2 HTTP/1.1" 200 15420 "-" "Googlebot-Image/1.0"',
            '66.249.66.3 - - [04/Sep/2026:08:15:34 +0000] "GET /crawled-url HTTP/1.1" 200 8920 "-" "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36 (compatible; Googlebot/2.1)"',
            '66.249.66.4 - - [04/Sep/2026:08:15:35 +0000] "GET /not-found HTTP/1.1" 404 1024 "-" "Googlebot/2.1"',
            '40.77.167.1 - - [04/Sep/2026:08:15:36 +0000] "GET /bing-orphan HTTP/1.1" 200 5120 "-" "Mozilla/5.0 (compatible; bingbot/2.0)"',
            '192.168.1.100 - - [04/Sep/2026:08:15:37 +0000] "GET /user-page HTTP/1.1" 200 7800 "-" "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"',
        ]
        with open(self.test_log, "w", encoding="utf-8") as f:
            f.write("\n".join(log_content) + "\n")

        db = database.DuckDBStorageEngine(self.test_duckdb, reset=True)
        try:
            stats = db.ingest_server_logs(self.test_log)
            self.assertEqual(stats["total_hits"], 6, "Total hits should match line count.")
            self.assertEqual(stats["bot_hits"], 4, "Googlebot hits should count 4 lines.")
            self.assertEqual(stats["bot_errors"], 1, "One Googlebot 404 error hit should be tracked.")
            self.assertGreaterEqual(stats["unique_urls"], 3, "Unique Googlebot URLs should be calculated.")

            # Verify server_logs table directly
            conn = db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM server_logs")
            self.assertEqual(cur.fetchone()[0], 6)

            cur.execute("SELECT bot_name, COUNT(*) FROM server_logs WHERE bot_name LIKE 'Google%' GROUP BY bot_name")
            bot_variants = dict(cur.fetchall())
            self.assertIn("Googlebot Desktop", bot_variants)
            self.assertIn("Googlebot Image", bot_variants)
            self.assertIn("Googlebot Smartphone", bot_variants)
        finally:
            db.close()

    def test_13_orphan_page_detection_hash_equi_join(self):
        """
        Test 13: CTE hash equi-join between crawled pages and server logs correctly identifies
        orphan pages and ignores crawled URLs and static asset noise.
        """
        db = database.DuckDBStorageEngine(self.test_duckdb, reset=True)
        try:
            conn = db.get_connection()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO pages (url, status_code, title) VALUES
                ('https://example.com/', 200, 'Home'),
                ('https://example.com/crawled-url', 200, 'Crawled Page'),
                ('https://example.com/about', 200, 'About');
            """)

            log_lines = [
                '66.249.66.1 - - [04/Sep/2026:08:15:32 +0000] "GET /crawled-url HTTP/1.1" 200 4210 "-" "Googlebot/2.1"',
                '66.249.66.2 - - [04/Sep/2026:08:15:33 +0000] "GET /secret-orphan-page HTTP/1.1" 200 15420 "-" "Googlebot/2.1"',
                '66.249.66.3 - - [04/Sep/2026:08:15:34 +0000] "GET /promo-orphan HTTP/1.1" 200 8920 "-" "Googlebot/2.1"',
                '66.249.66.4 - - [04/Sep/2026:08:15:35 +0000] "GET /static/style.css HTTP/1.1" 200 2048 "-" "Googlebot/2.1"',
            ]
            with open(self.test_log, "w", encoding="utf-8") as f:
                f.write("\n".join(log_lines) + "\n")

            stats = db.ingest_server_logs(self.test_log)
            orphans = db.get_orphan_pages()
            orphan_paths = [r["path"] for r in orphans]

            self.assertIn("/secret-orphan-page", orphan_paths)
            self.assertIn("/promo-orphan", orphan_paths)
            self.assertNotIn("/crawled-url", orphan_paths, "Crawled URL should NOT be an orphan.")
            self.assertNotIn("/static/style.css", orphan_paths, "Static CSS asset should be filtered out.")
            self.assertEqual(len(orphans), 2, f"Expected 2 orphans, found {len(orphans)}: {orphan_paths}")
        finally:
            db.close()


# =============================================================================
# 3. Interactive / CLI Simulation Runner
# =============================================================================

def run_live_simulation(start_url: str = None, max_pages: int = 50, max_depth: int = 5, concurrency: int = 4, respect_robots: bool = True):
    """
    Execute a live crawl simulation with rich terminal progress reporting.
    """
    print("\n" + "=" * 80)
    print(" BOOST IT LOCAL - LIVE E2E CRAWLER VERIFICATION")
    print("=" * 80)

    mock_ctx = None
    if not start_url:
        print("[*] Launching embedded mock HTTP server with full SEO test routes...")
        mock_ctx = MockServerContext()
        mock_ctx.__enter__()
        start_url = f"{mock_ctx.base_url}/"
        print(f"[+] Mock server listening at {mock_ctx.base_url}")

    db_path = "live_simulation_audit.db"
    if os.path.exists(db_path):
        try:
            os.remove(db_path)
        except OSError:
            pass

    print(f"[*] Target URL      : {start_url}")
    print(f"[*] Max Pages       : {max_pages}")
    print(f"[*] Max Depth       : {max_depth}")
    print(f"[*] Concurrency     : {concurrency}")
    print(f"[*] Respect Robots  : {respect_robots}")
    print(f"[*] Database Path   : {db_path}")
    print("-" * 80)

    db = database.SqliteStorageEngine(db_path, reset=True)
    ui_q = queue.Queue()
    done_event = threading.Event()
    stats = {"crawled": 0, "stopped": False, "errors": 0, "warnings": 0, "notices": 0}

    def on_done(crawled, stopped):
        stats["crawled"] = crawled
        stats["stopped"] = stopped
        done_event.set()

    t_start = time.time()
    crawler.crawl(
        start_url=start_url,
        max_pages=max_pages,
        max_depth=max_depth,
        respect_robots=respect_robots,
        concurrency=concurrency,
        db_engine=db,
        ui_queue=ui_q,
        on_done=on_done
    )

    # Stream events to terminal
    while not done_event.is_set() or not ui_q.empty():
        try:
            ev = ui_q.get(timeout=0.1)
            url = ev.get("url", "")
            code = ev.get("status_code", 0)
            issues = ev.get("issues", "")
            crawled = ev.get("crawled", 0)
            queued = ev.get("queued", 0)

            if "[Error]" in issues: stats["errors"] += 1
            if "[Warning]" in issues: stats["warnings"] += 1
            if "[Notice]" in issues: stats["notices"] += 1

            status_str = f"[{code}]" if code else "[ERR]"
            print(f" -> [{crawled:02d} crawled / {queued:02d} queued] {status_str:<6} {url[:55]:<55} | Issues: {ev.get('issue_count', 0)}")
        except queue.Empty:
            pass

    elapsed = time.time() - t_start

    print("-" * 80)
    print(f"[+] Crawl Completed in {elapsed:.2f}s")
    print(f"[+] Total Pages Crawled : {stats['crawled']}")
    print(f"[+] Total Errors Logged : {stats['errors']}")
    print(f"[+] Total Warnings      : {stats['warnings']}")
    print(f"[+] Total Notices       : {stats['notices']}")

    # Query summary from SQLite
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM pages;")
        db_pages = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM link_edges;")
        db_links = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM image_assets;")
        db_images = cur.fetchone()[0]
        print(f"[+] Database Records Saved -> Pages: {db_pages}, Link Edges: {db_links}, Image Assets: {db_images}")
    finally:
        conn.close()

    if mock_ctx:
        mock_ctx.__exit__(None, None, None)
        print("[+] Mock HTTP server terminated cleanly.")

    print("=" * 80 + "\n")
    return stats["crawled"] > 0


# =============================================================================
# 4. Entrypoint CLI Dispatcher
# =============================================================================

def main_cli():
    parser = argparse.ArgumentParser(description="Boost It Local E2E Crawler Test Harness & Live Simulation")
    parser.add_argument("--live", action="store_true", help="Run live CLI crawl simulation against mock test site")
    parser.add_argument("--url", type=str, default=None, help="Target URL to crawl (defaults to mock server if omitted)")
    parser.add_argument("--pages", type=int, default=50, help="Maximum pages to crawl")
    parser.add_argument("--depth", type=int, default=5, help="Maximum BFS crawl depth")
    parser.add_argument("--concurrency", type=int, default=4, help="Crawl thread concurrency")
    parser.add_argument("--no-robots", action="store_true", help="Ignore robots.txt rules")

    args, unknown = parser.parse_known_args()

    if args.live or args.url:
        success = run_live_simulation(
            start_url=args.url,
            max_pages=args.pages,
            max_depth=args.depth,
            concurrency=args.concurrency,
            respect_robots=not args.no_robots
        )
        sys.exit(0 if success else 1)
    else:
        # Run standard automated unittest suite
        print("Running Automated E2E Crawler Test Suite (unittest)...")
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestCrawlerE2ESuite)
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main_cli()
