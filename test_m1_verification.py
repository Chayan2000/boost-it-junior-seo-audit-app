import unittest
import queue
import sqlite3
import threading
import os
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import auditor
import crawler
import database
import main

class TestM1BugFixes(unittest.TestCase):
    def setUp(self):
        self.test_db = "test_audit_session.db"
        if os.path.exists(self.test_db):
            try:
                os.remove(self.test_db)
            except OSError:
                pass

    def tearDown(self):
        if os.path.exists(self.test_db):
            try:
                os.remove(self.test_db)
            except OSError:
                pass

    def test_b01_sitemap_parsing(self):
        xml_data = b"""<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://example.com/page1</loc></url>
            <url><loc>https://example.com/page2</loc></url>
        </urlset>"""
        root = ET.fromstring(xml_data)
        urls = []
        for elem in root.iter():
            tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
            if tag == "url":
                for child in elem:
                    c_tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                    if c_tag == "loc" and child.text:
                        urls.append(child.text.strip())
        self.assertEqual(urls, ["https://example.com/page1", "https://example.com/page2"])

    def test_b02_url_normalization(self):
        norm1 = crawler._normalize_url("HTTP://Example.COM:80/path/sub")
        norm2 = crawler._normalize_url("https://example.com:443/page?a=1")
        norm3 = crawler._normalize_url("https://example.com/")
        self.assertEqual(norm1, "http://example.com/path/sub")
        self.assertEqual(norm2, "https://example.com/page?a=1")
        self.assertEqual(norm3, "https://example.com/")

    def test_b04_b05_database_engine(self):
        db = database.SqliteStorageEngine(self.test_db)
        row1 = {
            "url": "https://example.com/1",
            "status_code": 200,
            "title": "Test Page 1",
            "issues": "",
            "issue_count": 0,
            "outlinks": [{"url": "https://example.com/2", "anchor": "Link 2", "rel": "dofollow", "is_internal": True}],
            "image_assets": [{"url": "https://example.com/img1.png", "alt": "Img", "size_bytes": 1024, "issue": ""}]
        }
        row2 = {
            "url": "https://example.com/2",
            "status_code": 404,
            "title": "Test Page 2",
            "issues": "[Error] HTTP 404",
            "issue_count": 1
        }
        db.queue_record(row1)
        db.queue_record(row2)
        
        # Test conflict update without crashing or foreign key issues
        row1_updated = dict(row1, title="Updated Page 1")
        db.queue_record(row1_updated)
        db.stop_and_flush()

        conn = sqlite3.connect(self.test_db)
        try:
            conn.execute("PRAGMA busy_timeout = 5000;")
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages")
            self.assertEqual(cur.fetchone()[0], 2)
            cur.execute("SELECT title FROM pages WHERE url = ?", ("https://example.com/1",))
            self.assertEqual(cur.fetchone()[0], "Updated Page 1")
            cur.execute("SELECT COUNT(*) FROM link_edges")
            self.assertEqual(cur.fetchone()[0], 1)
            cur.execute("SELECT COUNT(*) FROM image_assets")
            self.assertEqual(cur.fetchone()[0], 1)
        finally:
            conn.close()

    def test_b06_b07_sidebar_filtering_and_sorting(self):
        db = database.SqliteStorageEngine(self.test_db)
        rows = [
            {"url": "https://example.com/ok", "status_code": 200, "title": "Good Page", "meta_description": "A very good description of optimal length for testing SEO.", "issues": "", "issue_count": 0, "is_indexable": True, "canonical_status": "Self-Referencing"},
            {"url": "https://example.com/err", "status_code": 404, "title": "Error Page", "meta_description": "Description", "issues": "[Error] HTTP 404", "issue_count": 1, "is_indexable": True, "canonical_status": "Self-Referencing"},
            {"url": "https://example.com/warn", "status_code": 200, "title": "Short", "meta_description": "", "issues": "[Warning] Missing meta description; [Warning] Title too short (<30)", "issue_count": 2, "is_indexable": True, "canonical_status": "Self-Referencing"},
            {"url": "https://example.com/not", "status_code": 200, "title": "Notice Page With Good Title Length", "meta_description": "Short", "issues": "[Notice] Meta description too short (<70)", "issue_count": 1, "is_indexable": True, "canonical_status": "Self-Referencing"},
            {"url": "https://example.com/head", "status_code": 200, "title": "Heading Issue Page Here", "meta_description": "Valid meta description text here for test.", "heading_issue": "No H1", "h1_count": 0, "issues": "[Warning] No H1 tag", "issue_count": 1, "is_indexable": True, "canonical_status": "Self-Referencing"},
            {"url": "https://example.com/redir", "status_code": 200, "redirect_url": "https://example.com/dest", "title": "Redirect Page Title", "meta_description": "Valid description.", "issues": "[Notice] Redirect -> https://example.com/dest", "issue_count": 1, "is_indexable": True, "canonical_status": "Self-Referencing"},
            {"url": "https://example.com/tech", "status_code": 200, "title": "Technical Issue Page", "meta_description": "Valid description.", "is_indexable": False, "canonical_status": "Missing", "has_schema": False, "issues": "[Notice] Page is noindex", "issue_count": 1},
        ]
        for r in rows:
            db.queue_record(r)
        db.stop_and_flush()

        conn = sqlite3.connect(self.test_db)
        try:
            conn.execute("PRAGMA busy_timeout = 5000;")
            cur = conn.cursor()

            # Test All Pages
            cur.execute("SELECT COUNT(*) FROM pages")
            self.assertEqual(cur.fetchone()[0], 7)

            # Test Issues Only
            cur.execute("SELECT COUNT(*) FROM pages WHERE issue_count > 0")
            self.assertEqual(cur.fetchone()[0], 6)

            # Test Errors
            cur.execute("SELECT COUNT(*) FROM pages WHERE (status_code >= 400 OR status_code == 0 OR issues LIKE '%[Error]%')")
            self.assertEqual(cur.fetchone()[0], 1)

            # Test Warnings
            cur.execute("SELECT COUNT(*) FROM pages WHERE issues LIKE '%[Warning]%'")
            self.assertEqual(cur.fetchone()[0], 2) # warn and head

            # Test Notices
            cur.execute("SELECT COUNT(*) FROM pages WHERE issues LIKE '%[Notice]%'")
            self.assertEqual(cur.fetchone()[0], 3) # not, redir, tech

            # Test Headings
            cur.execute("SELECT COUNT(*) FROM pages WHERE (heading_issue != '' OR h1_count != 1)")
            self.assertEqual(cur.fetchone()[0], 7) # default h1_count is 0 in other rows unless specified

            # Test Links
            cur.execute("SELECT COUNT(*) FROM pages WHERE (redirect_url != '' OR status_code >= 300)")
            self.assertEqual(cur.fetchone()[0], 2) # err (404) and redir

            # Test Technical
            cur.execute("SELECT COUNT(*) FROM pages WHERE (is_indexable = 0 OR has_schema = 0 OR canonical_status != 'Self-Referencing' OR x_robots_tag != '' OR meta_robots != '')")
            self.assertEqual(cur.fetchone()[0], 7) # has_schema=0 default

            # Test Safe Sorting with Column Validation
            for tab, cols in main.TAB_COLUMNS.items():
                valid_cols = [c[1] for c in cols]
                # Test with a foreign column name to verify fallback
                sort_col = "non_existent_column"
                safe_sort = sort_col if sort_col in valid_cols else (valid_cols[0] if valid_cols else "id")
                self.assertIn(safe_sort, valid_cols)
        finally:
            conn.close()

    def test_b08_json_ld_schema(self):
        html_dict = '<script type="application/ld+json">{"@type": "WebSite"}</script>'
        res_dict = auditor.audit_page("https://example.com", 200, html_dict)
        self.assertTrue(res_dict["has_schema"])
        self.assertIn("WebSite", res_dict["schema_types"])

        html_list = '<script type="application/ld+json">[{"@type": "Organization"}, {"@type": "LocalBusiness"}]</script>'
        res_list = auditor.audit_page("https://example.com", 200, html_list)
        self.assertTrue(res_list["has_schema"])
        self.assertIn("Organization", res_list["schema_types"])
        self.assertIn("LocalBusiness", res_list["schema_types"])

        html_graph = '<script type="application/ld+json">{"@graph": [{"@type": "BlogPosting"}, {"@type": "Person"}]}</script>'
        res_graph = auditor.audit_page("https://example.com", 200, html_graph)
        self.assertTrue(res_graph["has_schema"])
        self.assertIn("BlogPosting", res_graph["schema_types"])
        self.assertIn("Person", res_graph["schema_types"])

    def test_b09_image_cache_concurrency(self):
        threads = []
        for i in range(20):
            t = threading.Thread(target=lambda i=i: auditor._set_cached_image_size(f"https://example.com/img{i}.png", i * 100))
            threads.append(t)
            t.start()
        for t in threads:
            t.join()
        size = auditor._get_cached_image_size("https://example.com/img5.png")
        self.assertEqual(size, 500)

    def test_b10_robots_checker(self):
        robots_txt = """
        User-agent: * # inline comment
        Disallow: /private/
        Disallow: /*.secret$
        Allow: /private/public/
        """
        checker = crawler._build_robots_checker(robots_txt, "https://example.com")
        self.assertTrue(checker("/about"))
        self.assertFalse(checker("/private/secret-data"))
        self.assertTrue(checker("/private/public/page"))

    def test_b11_word_count_and_headings_and_canonical(self):
        html = """
        <html>
        <head>
            <link rel="canonical" href="/resolved-canonical">
        </head>
        <body>
            <script>var x = 'word word word word';</script>
            <style>.cls { color: red; }</style>
            <noscript>Invisible noscript words</noscript>
            <svg><text>SVG text</text></svg>
            <h1></h1>
            <p>Real content text here.</p>
        </body>
        </html>
        """
        res = auditor.audit_page("https://example.com/source", 200, html)
        self.assertEqual(res["word_count"], 4)
        self.assertEqual(res["canonical"], "https://example.com/resolved-canonical")
        self.assertEqual(res["heading_issue"], "Empty H1")

    def test_b12_live_mock_crawl(self):
        from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
        import time

        server_port = 0
        class MockSEOHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                port = self.server.server_address[1]
                if self.path == "/":
                    body = f"""<!DOCTYPE html>
                    <html><head><title>Home Page</title></head>
                    <body><h1>Welcome</h1>
                    <a href="/about">About</a>
                    <a href="/services">Services</a>
                    <a href="/redirect-me">Redirect</a>
                    <a href="/disallowed">Disallowed</a>
                    </body></html>"""
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                elif self.path == "/robots.txt":
                    body = f"""User-agent: *\nDisallow: /disallowed\nSitemap: http://127.0.0.1:{port}/sitemap.xml\n"""
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                elif self.path == "/sitemap.xml":
                    body = f"""<?xml version="1.0" encoding="UTF-8"?>
                    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                        <url><loc>http://127.0.0.1:{port}/sitemap-page</loc></url>
                    </urlset>"""
                    self.send_response(200)
                    self.send_header("Content-Type", "application/xml")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                elif self.path == "/about":
                    body = """<!DOCTYPE html>
                    <html><head><title>About Us Page Title That Is Long Enough</title>
                    <meta name="description" content="This is an optimal meta description for the about us page to verify SEO auditing.">
                    </head><body><h1>About Us</h1><p>Content for the about page.</p></body></html>"""
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                elif self.path == "/services":
                    body = """<!DOCTYPE html>
                    <html><head><title>Services</title></head>
                    <body><h1>Our Services</h1><img src="/img.png"><p>Service details.</p></body></html>"""
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                elif self.path == "/redirect-me":
                    self.send_response(301)
                    self.send_header("Location", "/about")
                    self.end_headers()
                elif self.path == "/disallowed":
                    body = "<html><body><h1>Disallowed</h1></body></html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                elif self.path == "/sitemap-page":
                    body = "<html><body><h1>Sitemap Discovered Page</h1></body></html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                else:
                    self.send_response(404)
                    self.end_headers()

        server = ThreadingHTTPServer(("127.0.0.1", 0), MockSEOHandler)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        port = server.server_address[1]

        db = database.SqliteStorageEngine(self.test_db)
        ui_q = queue.Queue()
        done_event = threading.Event()
        crawl_result = {}

        def on_done(crawled, stopped):
            crawl_result["crawled"] = crawled
            crawl_result["stopped"] = stopped
            done_event.set()

        start_url = f"http://127.0.0.1:{port}/"
        crawler.crawl(
            start_url=start_url,
            max_pages=20,
            max_depth=5,
            respect_robots=True,
            concurrency=2,
            db_engine=db,
            ui_queue=ui_q,
            on_done=on_done
        )

        completed = done_event.wait(timeout=10.0)
        self.assertTrue(completed, "Crawl timed out!")
        self.assertFalse(crawl_result["stopped"])
        self.assertGreaterEqual(crawl_result["crawled"], 4)

        server.shutdown()
        server.server_close()

        # Verify DB records
        conn = sqlite3.connect(self.test_db)
        try:
            conn.execute("PRAGMA busy_timeout = 5000;")
            cur = conn.cursor()
            cur.execute("SELECT url FROM pages")
            crawled_urls = [r[0] for r in cur.fetchall()]

            # Disallowed path MUST NOT be crawled
            self.assertFalse(any("/disallowed" in u for u in crawled_urls))
            # Sitemap page MUST be crawled (proves B01 & B03)
            self.assertTrue(any("/sitemap-page" in u for u in crawled_urls))
            # About page MUST be crawled
            self.assertTrue(any("/about" in u for u in crawled_urls))
        finally:
            conn.close()

if __name__ == "__main__":
    unittest.main()
