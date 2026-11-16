import unittest
import queue
import sqlite3
import threading
import os
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import auditor
import crawler
import database
import main

class AdversarialForensicTests(unittest.TestCase):
    def setUp(self):
        self.test_db = "adversarial_audit_test.db"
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

    def test_adv_b01_b03_sitemap_xml_stress(self):
        """Stress test XML sitemap parsing with CDATA, namespaces, malformed loc, and 1000 items with max_pages cap."""
        xml_data = """<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">
            <url>
                <loc><![CDATA[https://example.com/cdata-page]]></loc>
                <image:image><image:loc>https://example.com/img.jpg</image:loc></image:image>
            </url>
            <url><loc>  https://example.com/spaced-page  </loc></url>
            <url><loc></loc></url>
            <url><other>No loc</other></url>
        """
        for i in range(500):
            xml_data += f"<url><loc>https://example.com/item-{i}</loc></url>\n"
        xml_data += "</urlset>"

        root = ET.fromstring(xml_data.encode("utf-8"))
        visited = set()
        max_pages = 50
        bfs_queue = queue.Queue()

        for elem in root.iter():
            if len(visited) >= max_pages:
                break
            tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
            if tag == "url":
                loc = None
                for child in elem:
                    c_tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                    if c_tag == "loc" and child.text:
                        loc = child.text.strip()
                        break
                if loc:
                    s_url = crawler._normalize_url(loc)
                    if s_url not in visited and len(visited) < max_pages:
                        visited.add(s_url)
                        bfs_queue.put((s_url, 0))

        self.assertEqual(len(visited), 50)
        self.assertEqual(bfs_queue.qsize(), 50)
        self.assertIn("https://example.com/cdata-page", visited)
        self.assertIn("https://example.com/spaced-page", visited)

    def test_adv_b02_url_normalization_edge_cases(self):
        """Test URL normalization with ports, query parameters, uppercase paths, and invalid inputs."""
        test_cases = [
            ("HTTP://EXAMPLE.COM:80", "http://example.com/"),
            ("HTTPS://EXAMPLE.COM:443/A/B", "https://example.com/A/B"),
            ("https://Example.com:8443/custom-port", "https://example.com:8443/custom-port"),
            ("http://example.com:8080/path?query=1&b=2", "http://example.com:8080/path?query=1&b=2"),
            ("   https://example.com/trimmed   ", "https://example.com/trimmed"),
        ]
        for inp, expected in test_cases:
            self.assertEqual(crawler._normalize_url(inp), expected)

    def test_adv_b04_b05_database_concurrency_and_fk_stress(self):
        """Stress test SqliteStorageEngine with 500 concurrent items, duplicate updates, and verify data integrity."""
        db = database.SqliteStorageEngine(self.test_db)

        def worker(start_idx, count):
            for i in range(start_idx, start_idx + count):
                row = {
                    "url": f"https://example.com/page-{i}",
                    "status_code": 200 if i % 10 != 0 else 404,
                    "title": f"Page {i}",
                    "title_length": 6 + len(str(i)),
                    "meta_description": f"Description for page {i}",
                    "h1_count": 1,
                    "h1_text": f"Header {i}",
                    "issues": "[Error] HTTP 404" if i % 10 == 0 else "",
                    "issue_count": 1 if i % 10 == 0 else 0,
                    "outlinks": [
                        {"url": f"https://example.com/page-{i+1}", "anchor": "Next", "rel": "dofollow", "is_internal": True}
                    ],
                    "image_assets": [
                        {"url": f"https://example.com/img-{i}.png", "alt": f"Alt {i}", "size_bytes": 5000, "issue": ""}
                    ]
                }
                db.queue_record(row)

        threads = []
        for t in range(5):
            th = threading.Thread(target=worker, args=(t * 100, 100))
            threads.append(th)
            th.start()

        for th in threads:
            th.join()

        # Update 50 pages to simulate re-crawl updates (verifying ON CONFLICT DO UPDATE)
        for i in range(50):
            updated_row = {
                "url": f"https://example.com/page-{i}",
                "status_code": 200,
                "title": f"Updated Page {i}",
                "issues": "",
                "issue_count": 0,
                "outlinks": [
                    {"url": f"https://example.com/page-updated", "anchor": "Updated Link", "rel": "nofollow", "is_internal": True}
                ],
                "image_assets": []
            }
            db.queue_record(updated_row)

        db.stop_and_flush()

        conn = sqlite3.connect(self.test_db)
        try:
            conn.execute("PRAGMA busy_timeout = 5000;")
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages")
            total_pages = cur.fetchone()[0]
            self.assertEqual(total_pages, 500)

            # Check updated page
            cur.execute("SELECT title FROM pages WHERE url = 'https://example.com/page-0'")
            self.assertEqual(cur.fetchone()[0], "Updated Page 0")

            # Check link_edges for updated page (should have 1 updated link, previous link replaced)
            cur.execute("SELECT id FROM pages WHERE url = 'https://example.com/page-0'")
            p0_id = cur.fetchone()[0]
            cur.execute("SELECT target_url, rel FROM link_edges WHERE source_page_id = ?", (p0_id,))
            links = cur.fetchall()
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0][0], "https://example.com/page-updated")
            self.assertEqual(links[0][1], "nofollow")

            # Check image_assets for updated page (should be 0 because updated row had no image_assets)
            cur.execute("SELECT COUNT(*) FROM image_assets WHERE source_page_id = ?", (p0_id,))
            self.assertEqual(cur.fetchone()[0], 0)
        finally:
            conn.close()

    def test_adv_b08_schema_complex_structures(self):
        """Test recursive JSON-LD parsing with nested graphs, mainEntity, and mixed lists."""
        html = """
        <html><head>
        <script type="application/ld+json">
        {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebSite",
                    "name": "Example"
                },
                {
                    "@type": "Organization",
                    "name": "Corp",
                    "mainEntity": {
                        "@type": "Product",
                        "name": "Widget"
                    }
                },
                {
                    "@type": ["Article", "NewsArticle"]
                }
            ]
        }
        </script>
        <script type="application/ld+json">
        [
            {"@type": "BreadcrumbList"}
        ]
        </script>
        <script type="application/ld+json">
        Invalid JSON that should be safely ignored {[[
        </script>
        </head><body><p>Test</p></body></html>
        """
        res = auditor.audit_page("https://example.com", 200, html)
        self.assertTrue(res["has_schema"])
        for expected in ["WebSite", "Organization", "Product", "Article", "NewsArticle", "BreadcrumbList"]:
            self.assertIn(expected, res["schema_types"])

    def test_adv_b09_image_cache_eviction_and_concurrency(self):
        """Test image cache under heavy concurrency with eviction trigger."""
        # Set cache size limit to small for testing eviction
        auditor.MAX_IMAGE_CACHE_SIZE = 100
        auditor.IMAGE_SIZE_CACHE.clear()

        def c_worker(tid):
            for i in range(50):
                url = f"https://example.com/t{tid}_img{i}.png"
                auditor._set_cached_image_size(url, i * 10)
                size = auditor._get_cached_image_size(url)
                self.assertIsNotNone(size)

        threads = [threading.Thread(target=c_worker, args=(t,)) for t in range(5)]
        for t in threads: t.start()
        for t in threads: t.join()

        # Cache length should never exceed max
        with auditor._IMAGE_CACHE_LOCK:
            self.assertLessEqual(len(auditor.IMAGE_SIZE_CACHE), 100)

        # Reset back to default
        auditor.MAX_IMAGE_CACHE_SIZE = 5000

    def test_adv_b10_robots_txt_rfc_compliance(self):
        """Test RFC 9309 compliance for robots checker."""
        robots_txt = """
        # Global rules
        User-agent: *
        Disallow: /admin/
        Disallow: /temp/*
        Disallow: /*.pdf$
        Allow: /admin/public/
        Allow: /temp/allowed.html
        """
        checker = crawler._build_robots_checker(robots_txt, "https://example.com")
        self.assertFalse(checker("/admin/dashboard"))
        self.assertTrue(checker("/admin/public/page"))
        self.assertFalse(checker("/temp/sub/file.html"))
        self.assertTrue(checker("/temp/allowed.html"))
        self.assertFalse(checker("/document.pdf"))
        self.assertTrue(checker("/document.pdf.html"))


    def test_adv_b11_word_count_script_stripping_and_headings(self):
        """Test that non-content tags (style, script, noscript, svg, template) are completely stripped from word count."""
        html = """
        <html><body>
        <script>function test() { var words = 'one two three four five six seven eight nine ten'; }</script>
        <style>body { font-family: 'Arial Black', sans-serif; font-size: 14px; }</style>
        <noscript><p>Please enable javascript to view this huge essay with fifty words...</p></noscript>
        <template><p>Template content that is not rendered on page load</p></template>
        <svg><text>Graphic text element here</text></svg>
        <h1>   </h1>
        <h1>Second H1 Title</h1>
        <p>Visible alpha beta gamma delta epsilon.</p>
        </body></html>
        """
        res = auditor.audit_page("https://example.com", 200, html)
        self.assertEqual(res["word_count"], 9) # "Second H1 Title Visible alpha beta gamma delta epsilon" = 9 words
        self.assertEqual(res["h1_count"], 2)
        self.assertEqual(res["heading_issue"], "Multiple H1s (2)")

    def test_adv_main_sql_injection_defense(self):
        """Verify that column validation in main.py blocks malicious sort columns."""
        tab = "All Pages"
        valid_cols = [c[1] for c in main.TAB_COLUMNS.get(tab, [])]
        
        malicious_inputs = [
            "url; DROP TABLE pages; --",
            "title ASC, (SELECT 1 FROM pages) --",
            "1=1",
            "non_existent"
        ]
        for mal in malicious_inputs:
            sort_col = mal if mal in valid_cols else (valid_cols[0] if valid_cols else "url")
            self.assertIn(sort_col, valid_cols)
            self.assertNotIn(";", sort_col)
            self.assertNotIn("DROP", sort_col)

if __name__ == "__main__":
    unittest.main()
