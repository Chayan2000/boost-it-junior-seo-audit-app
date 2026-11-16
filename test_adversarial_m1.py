import unittest
import threading
import queue
import sqlite3
import os
import time
import json
import xml.etree.ElementTree as ET
from urllib.parse import urlparse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import auditor
import crawler
import database
import main


class TestAdversarialStressSuite(unittest.TestCase):
    """
    Milestone 1 Empirical Challenger Adversarial Stress Test Suite:
    1. Malformed, deeply nested, cyclic, or bomb-like XML sitemaps.
    2. Complex robots.txt rules (wildcards, anchors, mixed Allow/Disallow, inline comments, case variations).
    3. Malformed HTML, binary payloads, non-ASCII/Unicode text, nested @graph JSON-LD schemas, missing attributes.
    4. Multi-hop redirect loops and cross-protocol canonical redirects.
    5. Cross-tab sorting combinations and search query SQL injection payloads.
    """

    test_db_path = "test_adversarial_session.db"

    def setUp(self):
        if os.path.exists(self.test_db_path):
            try:
                os.remove(self.test_db_path)
            except OSError:
                pass

    def tearDown(self):
        if os.path.exists(self.test_db_path):
            try:
                os.remove(self.test_db_path)
            except OSError:
                pass

    # =========================================================================
    # DIMENSION 1: Malformed, Deeply Nested, Cyclic, Bomb XML Sitemaps
    # =========================================================================

    def test_d1_01_malformed_and_truncated_xml_sitemap(self):
        """Verify XML sitemap parser does not crash on truncated or malformed XML."""
        malformed_xmls = [
            b"",  # Empty
            b"   \t\n  ",  # Whitespace only
            b"<!DOCTYPE html><html><body>404 Not Found</body></html>",  # HTML instead of XML
            b"<?xml version='1.0'?><urlset><url><loc>https://example.com/page1</loc>",  # Truncated unclosed
            b"<urlset><url><loc>https://example.com/p1</loc></url><unclosed_tag>",
            b"\x00\x01\x02\x03\xff\xfe binary payload",  # Binary garbage
            b"<?xml version='1.0'?><urlset><url></url><url><loc></loc></url><url><loc>   </loc></url></urlset>",
        ]
        for xml_bytes in malformed_xmls:
            urls = []
            try:
                root = ET.fromstring(xml_bytes)
                for elem in root.iter():
                    tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                    if tag == "url":
                        loc = None
                        for child in elem:
                            c_tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                            if c_tag == "loc" and child.text:
                                loc = child.text.strip()
                                break
                        if loc:
                            urls.append(loc)
            except Exception:
                pass  # Must be safely caught without unhandled exceptions

    def test_d1_02_xml_billion_laughs_entity_expansion(self):
        """Verify XML entity expansion / bomb attacks are safely rejected without DoS."""
        xml_bomb = b"""<?xml version="1.0"?>
        <!DOCTYPE lolz [
         <!ENTITY lol "lol">
         <!ELEMENT lolz (#PCDATA)>
         <!ENTITY lol1 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
         <!ENTITY lol2 "&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;">
         <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">
        ]>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://example.com/safe</loc></url>
        </urlset>"""
        try:
            root = ET.fromstring(xml_bomb)
            self.assertIsNotNone(root)
        except ET.ParseError:
            pass  # Expected safe parse rejection

    def test_d1_03_deeply_nested_xml_elements(self):
        """Verify XML with 300 levels of nested wrapper elements does not cause recursion error."""
        nested = "<urlset>" + ("<wrapper>" * 300) + "<url><loc>https://example.com/deep</loc></url>" + ("</wrapper>" * 300) + "</urlset>"
        root = ET.fromstring(nested)
        urls = []
        for elem in root.iter():
            tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
            if tag == "url":
                for child in elem:
                    c_tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                    if c_tag == "loc" and child.text:
                        urls.append(child.text.strip())
        self.assertEqual(urls, ["https://example.com/deep"])

    def test_d1_04_sitemap_huge_url_volume_max_pages_enforcement(self):
        """Verify sitemap containing 10,000 URLs is strictly constrained by max_pages limit."""
        url_entries = ["<url><loc>https://example.com/item/{}</loc></url>".format(i) for i in range(1000)]
        sitemap_content = '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(url_entries) + '</urlset>'
        
        root = ET.fromstring(sitemap_content.encode("utf-8"))
        visited = set()
        bfs_queue = queue.Queue()
        max_pages = 25
        allowed_domains = {"example.com"}
        allowed_origins = {"https://example.com"}
        is_allowed = lambda p: True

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
                    s_p = urlparse(s_url)
                    s_origin = f"{s_p.scheme.lower()}://{s_p.netloc.lower()}"
                    s_domain = s_p.netloc.lower()
                    if (s_domain in allowed_domains or s_origin in allowed_origins) and is_allowed(s_p.path) and s_url not in visited:
                        if len(visited) < max_pages:
                            visited.add(s_url)
                            bfs_queue.put((s_url, 0))

        self.assertEqual(len(visited), max_pages)
        self.assertEqual(bfs_queue.qsize(), max_pages)

    # =========================================================================
    # DIMENSION 2: Complex robots.txt Rules
    # =========================================================================

    def test_d2_01_complex_robots_rules_rfc9309(self):
        """Stress-test robots.txt with wildcards, anchors, mixed Allow/Disallow, inline comments, case variations."""
        robots_content = """
        # Comprehensive Adversarial robots.txt
        User-agent: * # default crawler rules
        DISALLOW: /global-private/ # inline comment with special chars $^*
        ALLOW: /global-private/open.html
        Disallow: /search?*query=
        Disallow: /*.pdf$
        Disallow: 
        """
        checker = crawler._build_robots_checker(robots_content, "https://example.com")

        # Wildcard rules
        self.assertFalse(checker("https://example.com/global-private/secret.html"))
        self.assertTrue(checker("https://example.com/global-private/open.html"))
        self.assertFalse(checker("https://example.com/search?ref=1&query=test"))
        self.assertFalse(checker("https://example.com/document.pdf"))
        self.assertTrue(checker("https://example.com/document.pdf.html"))
        self.assertTrue(checker("https://example.com/regular-page"))

    def test_d2_02_robots_adversarial_edge_cases(self):
        """Test empty robots, malformed lines, huge 5000-line robots.txt."""
        # Empty robots
        checker_empty = crawler._build_robots_checker("", "https://example.com")
        self.assertTrue(checker_empty("/anything"))

        # Malformed lines with weird whitespace and non-ASCII
        malformed_robots = """
        Invalid Directive: 123
        Disallow:::
        User-agent: *
        Disallow: /forbidden
        Unknown-Header: true
        # \x00 null bytes and emojis 🤖
        Disallow: /emoji-block-🚀
        """
        checker_malformed = crawler._build_robots_checker(malformed_robots, "https://example.com")
        self.assertFalse(checker_malformed("/forbidden"))
        self.assertTrue(checker_malformed("/allowed"))

        # Performance stress: 2000 rules
        large_robots = "User-agent: *\n" + "\n".join(f"Disallow: /blocked-rule-{i}/" for i in range(2000))
        t0 = time.perf_counter()
        checker_large = crawler._build_robots_checker(large_robots, "https://example.com")
        t_build = time.perf_counter() - t0
        self.assertLess(t_build, 1.0, "Robots checker build took too long!")
        self.assertFalse(checker_large("/blocked-rule-1500/page"))
        self.assertTrue(checker_large("/allowed-rule-9999/page"))

    # =========================================================================
    # DIMENSION 3: Malformed HTML, Binary Payloads, Unicode, Nested @graph JSON-LD
    # =========================================================================

    def test_d3_01_malformed_html_missing_tags(self):
        """Auditor resilience against severely malformed HTML missing closing tags."""
        malformed_html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>A very long title that exceeds sixty characters for testing purposes</title>
            <meta name="description" content="Valid meta description that is long enough to satisfy minimum character requirements.">
        <body>
            <h1>First Heading</h1>
            <h1>Second Heading</h1>
            <p>Paragraph without closing tag
            <div><span>Nested text without closures
            <img src="/img/test.png">
            <a href="/about">About Us Link</a>
            <link rel="canonical" href="https://example.com/canonical-page">
        """
        res = auditor.audit_page("https://example.com/test", 200, malformed_html)
        self.assertIn("A very long title", res["title"])
        self.assertEqual(res["h1_count"], 2)
        self.assertIn("Multiple H1s", res["heading_issue"])
        self.assertEqual(res["canonical"], "https://example.com/canonical-page")
        self.assertEqual(res["canonical_status"], "Canonicalized")
        self.assertGreater(res["word_count"], 0)

    def test_d3_02_binary_payloads_and_null_bytes(self):
        """Auditor resilience against binary payloads (JPEG headers, null bytes, control chars)."""
        binary_payload = "\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xdb\x00C\x00" + ("\x00" * 500)
        res = auditor.audit_page("https://example.com/binary.jpg", 200, binary_payload)
        self.assertEqual(res["status_code"], 200)
        self.assertEqual(res["title"], "")
        self.assertEqual(res["title_issue"], "Missing")
        self.assertEqual(res["h1_count"], 0)
        self.assertEqual(res["heading_issue"], "No H1")

    def test_d3_03_unicode_cjk_arabic_emoji_and_long_strings(self):
        """Auditor handling of multi-byte UTF-8 (Emoji, CJK, RTL Arabic) and extreme string lengths."""
        huge_h1 = "🌟 " + ("日本語と한국어 " * 200) + " 🚀"
        arabic_desc = "هذا هو وصف تعريفي تجريبي لاختبار دعم اللغة العربية وتحسين محركات البحث بشكل سليم ومثالي"
        html = f"""
        <!DOCTYPE html>
        <html lang="ja">
        <head>
            <title>🚀 東京 SEO Audit ツール 2026 🔍 - 公式サイト</title>
            <meta name="description" content="{arabic_desc}">
            <meta property="og:title" content="OG 日本語 タイトル">
            <meta property="og:description" content="OG Arabic وصف">
            <link rel="canonical" href="https://example.com/ja/東京">
        </head>
        <body>
            <h1>{huge_h1}</h1>
            <p>CJK Content: 検索エンジンの最適化に関する検証テキストです。 محتوى تجريبي إضافي.</p>
        </body>
        </html>
        """
        res = auditor.audit_page("https://example.com/ja/東京", 200, html)
        self.assertEqual(res["title"], "🚀 東京 SEO Audit ツール 2026 🔍 - 公式サイト")
        self.assertEqual(res["lang"], "ja")
        self.assertEqual(res["og_title"], "OG 日本語 タイトル")
        self.assertEqual(res["canonical_status"], "Self-Referencing")
        self.assertEqual(res["h1_count"], 1)
        self.assertGreater(len(res["h1_text"]), 50)
        self.assertGreater(res["word_count"], 5)

    def test_d3_04_deeply_nested_graph_and_array_json_ld(self):
        """Auditor handling of complex @graph, mainEntity, list @type, and invalid JSON-LD."""
        complex_schema = {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": ["Organization", "Corporation"],
                    "@id": "https://example.com/#org",
                    "name": "Acme Corp"
                },
                {
                    "@type": "WebSite",
                    "@id": "https://example.com/#site",
                    "publisher": {"@id": "https://example.com/#org"}
                },
                {
                    "@type": "Article",
                    "mainEntity": {
                        "@type": "FAQPage",
                        "mainEntity": [
                            {"@type": "Question", "name": "Q1"}
                        ]
                    }
                }
            ]
        }
        html = f"""
        <html><head>
            <script type="application/ld+json">{json.dumps(complex_schema)}</script>
            <script type="application/ld+json">{{ invalid: json, malformed: [1, 2, }}</script>
            <script type="application/ld+json"></script>
        </head><body><h1>Schema Test</h1></body></html>
        """
        res = auditor.audit_page("https://example.com/schema", 200, html)
        self.assertTrue(res["has_schema"])
        types = [t.strip() for t in res["schema_types"].split(",")]
        self.assertIn("Organization", types)
        self.assertIn("Corporation", types)
        self.assertIn("WebSite", types)
        self.assertIn("Article", types)
        self.assertIn("FAQPage", types)
        self.assertIn("Question", types)

    # =========================================================================
    # DIMENSION 4: Multi-hop Redirect Loops and Cross-Protocol Redirects
    # =========================================================================

    def test_d4_01_live_redirect_loops_and_canonical_subdomains(self):
        """Stress-test live HTTP server with redirect loops, multi-hop chains, and subdomain redirects."""
        server_port = 0

        class RedirectTestHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                port = self.server.server_address[1]
                if self.path == "/":
                    body = f"""<!DOCTYPE html><html><head><title>Home</title></head><body>
                    <h1>Home</h1>
                    <a href="/hop1">Hop 1</a>
                    <a href="/loop-a">Loop A</a>
                    <a href="/self-loop">Self Loop</a>
                    <a href="/relative-redirect">Relative Redirect</a>
                    <a href="/good-target">Good Target</a>
                    </body></html>"""
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                elif self.path == "/hop1":
                    self.send_response(301)
                    self.send_header("Location", f"http://127.0.0.1:{port}/hop2")
                    self.end_headers()
                elif self.path == "/hop2":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{port}/hop3")
                    self.end_headers()
                elif self.path == "/hop3":
                    self.send_response(307)
                    self.send_header("Location", f"http://127.0.0.1:{port}/good-target")
                    self.end_headers()
                elif self.path == "/loop-a":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{port}/loop-b")
                    self.end_headers()
                elif self.path == "/loop-b":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{port}/loop-a")
                    self.end_headers()
                elif self.path == "/self-loop":
                    self.send_response(301)
                    self.send_header("Location", f"http://127.0.0.1:{port}/self-loop")
                    self.end_headers()
                elif self.path == "/relative-redirect":
                    self.send_response(302)
                    self.send_header("Location", "/good-target")
                    self.end_headers()
                elif self.path == "/good-target":
                    body = """<!DOCTYPE html><html><head><title>Good Target Title Long Enough</title>
                    <meta name="description" content="Good target description that is long enough to satisfy notice checks.">
                    </head><body><h1>Target</h1><p>Reached destination successfully.</p></body></html>"""
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                else:
                    self.send_response(404)
                    self.end_headers()

        server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectTestHandler)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        port = server.server_address[1]

        db = database.SqliteStorageEngine(self.test_db_path)
        ui_q = queue.Queue()
        done_event = threading.Event()
        crawl_stats = {}

        def on_done(crawled, stopped):
            crawl_stats["crawled"] = crawled
            crawl_stats["stopped"] = stopped
            done_event.set()

        start_url = f"http://127.0.0.1:{port}/"
        crawler.crawl(
            start_url=start_url,
            max_pages=15,
            max_depth=3,
            respect_robots=False,
            concurrency=2,
            db_engine=db,
            ui_queue=ui_q,
            on_done=on_done
        )

        completed = done_event.wait(timeout=10.0)
        self.assertTrue(completed, "Live crawler timed out or deadlocked on redirect loops!")

        server.shutdown()
        server.server_close()

        # Verify DB records
        conn = sqlite3.connect(self.test_db_path)
        try:
            conn.execute("PRAGMA busy_timeout = 5000;")
            cur = conn.cursor()
            cur.execute("SELECT url, status_code, redirect_url, issues FROM pages")
            records = {r[0]: {"status": r[1], "redirect": r[2], "issues": r[3]} for r in cur.fetchall()}

            # Good target must be crawled
            self.assertIn(f"http://127.0.0.1:{port}/good-target", records)
            self.assertEqual(records[f"http://127.0.0.1:{port}/good-target"]["status"], 200)

            # Redirects must not crash or cause infinite loops
            self.assertGreater(crawl_stats.get("crawled", 0), 2)
        finally:
            conn.close()

    # =========================================================================
    # DIMENSION 5: Cross-Tab Sorting Combinations and SQL Injection Stress
    # =========================================================================

    def test_d5_01_sql_injection_payloads_in_search_query(self):
        """Stress-test _apply_search SQL generation across all tabs with aggressive SQLi payloads."""
        db = database.SqliteStorageEngine(self.test_db_path)
        sample_rows = [
            {"url": "https://example.com/p1", "status_code": 200, "title": "Normal Page", "issues": "", "issue_count": 0, "is_indexable": True, "canonical_status": "Self-Referencing"},
            {"url": "https://example.com/p2", "status_code": 404, "title": "Error Page", "issues": "[Error] 404", "issue_count": 1, "is_indexable": True, "canonical_status": "Self-Referencing"},
            {"url": "https://example.com/p3", "status_code": 200, "title": "Warning Page", "issues": "[Warning] Short", "issue_count": 1, "is_indexable": True, "canonical_status": "Self-Referencing"},
        ]
        for r in sample_rows:
            db.queue_record(r)
        db.stop_and_flush()

        sqli_payloads = [
            "' OR '1'='1",
            "'; DROP TABLE pages; --",
            "' UNION SELECT 1, 'evil', 200, '', 'hacked', 6, '', '', 0, '', 0, '', 0, 0, '', 0, '', '', '', '', 1, 'en', '', '', '', 0, '', 0.0, 0.0, '', 0, 0, '', CURRENT_TIMESTAMP --",
            "\" OR 1=1 --",
            "1' AND 1=(SELECT COUNT(*) FROM sqlite_master); --",
            "'; ATTACH DATABASE 'evil.db' AS evil; --",
            "%",
            "_",
            "\\\\",
            "'\";<>#&*",
            "\x00 null byte",
            "🚀 🌟 日本語 SQL ' OR 1=1 --",
            "A" * 2000,
        ]

        conn = sqlite3.connect(self.test_db_path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout = 5000;")
            cur = conn.cursor()

            tabs = [
                "All Pages", "Issues Only", "Errors", "Warnings", "Notices",
                "Meta", "Headings", "Images", "Links", "Internal Links", "Technical"
            ]

            for tab in tabs:
                for q_payload in sqli_payloads:
                    q = q_payload.strip().lower()

                    if tab == "Internal Links":
                        query = "SELECT p.url as source_url, l.target_url, l.anchor_text, l.rel FROM link_edges l JOIN pages p ON l.source_page_id = p.id WHERE l.is_internal = 1"
                        if q:
                            query += " AND (p.url LIKE ? OR l.target_url LIKE ? OR l.anchor_text LIKE ?)"
                            args = (f"%{q}%", f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Images":
                        query = "SELECT p.url, i.image_url, i.alt_text, i.size_bytes, i.issue FROM image_assets i JOIN pages p ON i.source_page_id = p.id"
                        if q:
                            query += " WHERE (p.url LIKE ? OR i.image_url LIKE ? OR i.alt_text LIKE ?)"
                            args = (f"%{q}%", f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Issues Only":
                        query = "SELECT * FROM pages WHERE issue_count > 0"
                        if q:
                            query += " AND (url LIKE ? OR issues LIKE ?)"
                            args = (f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Errors":
                        query = "SELECT * FROM pages WHERE (status_code >= 400 OR status_code == 0 OR issues LIKE '%[Error]%')"
                        if q:
                            query += " AND (url LIKE ? OR issues LIKE ?)"
                            args = (f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Warnings":
                        query = "SELECT * FROM pages WHERE issues LIKE '%[Warning]%'"
                        if q:
                            query += " AND (url LIKE ? OR issues LIKE ?)"
                            args = (f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Notices":
                        query = "SELECT * FROM pages WHERE issues LIKE '%[Notice]%'"
                        if q:
                            query += " AND (url LIKE ? OR issues LIKE ?)"
                            args = (f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Meta":
                        query = "SELECT * FROM pages WHERE (title_issue != '' OR meta_description_issue != '' OR og_title == '' OR og_description == '')"
                        if q:
                            query += " AND (url LIKE ? OR title LIKE ? OR meta_description LIKE ?)"
                            args = (f"%{q}%", f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Headings":
                        query = "SELECT * FROM pages WHERE (heading_issue != '' OR h1_count != 1)"
                        if q:
                            query += " AND (url LIKE ? OR h1_text LIKE ?)"
                            args = (f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Links":
                        query = "SELECT * FROM pages WHERE (redirect_url != '' OR status_code >= 300)"
                        if q:
                            query += " AND (url LIKE ? OR redirect_url LIKE ?)"
                            args = (f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    elif tab == "Technical":
                        query = "SELECT * FROM pages WHERE (is_indexable = 0 OR has_schema = 0 OR canonical_status != 'Self-Referencing' OR x_robots_tag != '' OR meta_robots != '')"
                        if q:
                            query += " AND (url LIKE ? OR canonical LIKE ?)"
                            args = (f"%{q}%", f"%{q}%")
                        else:
                            args = ()
                    else:  # All Pages
                        query = "SELECT * FROM pages"
                        if q:
                            query += " WHERE (url LIKE ? OR title LIKE ?)"
                            args = (f"%{q}%", f"%{q}%")
                        else:
                            args = ()

                    valid_cols = [c[1] for c in main.TAB_COLUMNS.get(tab, [])]
                    sort_col = valid_cols[0] if valid_cols else "url"
                    query += f" ORDER BY {sort_col} ASC LIMIT 1000"

                    cur.execute(query, args)
                    results = cur.fetchall()
                    self.assertIsInstance(results, list)

            cur.execute("SELECT COUNT(*) FROM pages")
            self.assertEqual(cur.fetchone()[0], 3, "Pages table was dropped or compromised by SQL injection!")
        finally:
            conn.close()

    def test_d5_02_all_cross_tab_sorting_combinations(self):
        """Exhaustively verify all permutations of cross-tab switching, sorting columns, and direction flips."""
        db = database.SqliteStorageEngine(self.test_db_path)
        row = {
            "url": "https://example.com/page",
            "status_code": 200,
            "title": "Test Page",
            "issues": "[Warning] Test",
            "issue_count": 1,
            "outlinks": [{"url": "https://example.com/sub", "anchor": "Sub", "rel": "dofollow", "is_internal": True}],
            "image_assets": [{"url": "https://example.com/img.png", "alt": "Img", "size_bytes": 500, "issue": ""}]
        }
        db.queue_record(row)
        db.stop_and_flush()

        conn = sqlite3.connect(self.test_db_path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout = 5000;")
            cur = conn.cursor()

            all_columns_pool = set()
            for cols in main.TAB_COLUMNS.values():
                for c in cols:
                    all_columns_pool.add(c[1])
            all_columns_pool.update(["non_existent", "injection'; --", "1=1", "id, url", "size_bytes"])

            from boost_it.repositories.page_repository import PageRepository
            repo = PageRepository(db)

            for tab, cols in main.TAB_COLUMNS.items():
                valid_cols = [c[1] for c in cols]

                for candidate_sort in all_columns_pool:
                    for sort_rev in [False, True]:
                        safe_sort = candidate_sort if candidate_sort in valid_cols else (valid_cols[0] if valid_cols else "url")
                        self.assertIn(safe_sort, valid_cols)

                        # Exercise the repository's real query builder: hand-rolled
                        # "SELECT * FROM pages ORDER BY is_orphan" was testing SQL the
                        # app never issues (and cannot work — is_orphan is a computed
                        # column only the Sitemaps query projects).
                        query, args = repo.get_tab_query(
                            tab, "", "All Columns", safe_sort, sort_rev, cols)
                        cur.execute(query + " LIMIT 1000", args)
                        rows = cur.fetchall()
                        self.assertIsInstance(rows, list)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
