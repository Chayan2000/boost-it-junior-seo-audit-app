"""
tests/test_new_features.py

Cover for the second round of gap fixes: structured-data validation, duplicate
content hashing, URL page groups, the issue-occurrence index, external link
checking, sitemap generation, crawler authentication and the settings schema.
"""

import base64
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
import exporter  # noqa: E402
from boost_it.domain.issue_index import parse_issues, normalize_issue_title  # noqa: E402
from boost_it.repositories.database import DuckDBStorageEngine  # noqa: E402
from boost_it.ui.components.settings_dialog import DEFAULTS  # noqa: E402


def _page(title="A page title that is long enough to pass", body="", head=""):
    return (f'<html lang="en"><head><title>{title}</title>{head}</head>'
            f'<body>{body}</body></html>')


class TestIssueIndex(unittest.TestCase):
    def test_severity_and_tag_stripping(self):
        parsed = parse_issues("[Error] Missing title; [Warning] Missing canonical tag; [Notice] Low word count (<300)")
        self.assertEqual([p["severity"] for p in parsed], ["Error", "Warning", "Notice"])
        self.assertEqual(parsed[0]["title"], "Missing title")
        self.assertEqual(parsed[2]["detail"], "(<300)")

    def test_orphan_tag_is_a_warning(self):
        parsed = parse_issues("[Orphan] No internal links")
        self.assertEqual(parsed[0]["severity"], "Warning")
        self.assertEqual(parsed[0]["title"], "No internal links")

    def test_counts_are_collapsed_for_grouping(self):
        self.assertEqual(normalize_issue_title("7 image(s) missing alt text"), "Images missing alt text")
        self.assertEqual(normalize_issue_title("Canonicalized to https://example.com/x"),
                         "Canonicalized to a different URL")

    def test_empty_string(self):
        self.assertEqual(parse_issues(""), [])


class TestSchemaValidation(unittest.TestCase):
    def _issues(self, ld_json):
        html = _page(body="<h1>Hi</h1><p>" + "word " * 400 + "</p>",
                     head=f'<script type="application/ld+json">{ld_json}</script>')
        return auditor.audit_page("https://example.com/", 200, html, "")["issues"]

    def test_local_business_required_fields(self):
        issues = self._issues('{"@type":"LocalBusiness","name":"Acme"}')
        self.assertIn("Schema LocalBusiness missing required field(s): address", issues)

    def test_postal_address_parts(self):
        issues = self._issues(
            '{"@type":"LocalBusiness","name":"Acme","address":{"@type":"PostalAddress",'
            '"streetAddress":"1 High St"}}')
        self.assertIn("PostalAddress missing", issues)
        self.assertIn("addressLocality", issues)

    def test_product_missing_offers(self):
        issues = self._issues('{"@type":"Product","name":"Widget","image":"/w.jpg"}')
        self.assertIn("Schema Product missing required field(s): offers", issues)

    def test_invalid_jsonld_is_reported(self):
        issues = self._issues("{this is not json}")
        self.assertIn("Invalid JSON-LD", issues)

    def test_valid_local_business_has_no_schema_warnings(self):
        issues = self._issues(
            '{"@type":"LocalBusiness","name":"Acme","telephone":"+44 1","url":"https://example.com",'
            '"openingHoursSpecification":[],"geo":{"@type":"GeoCoordinates"},'
            '"address":{"@type":"PostalAddress","streetAddress":"1 High St",'
            '"addressLocality":"London","postalCode":"E1","addressCountry":"GB"}}')
        self.assertNotIn("missing required field", issues)


class TestContentHashAndGroups(unittest.TestCase):
    def test_identical_text_same_hash_and_section_grouped(self):
        body = "<h1>Service</h1><p>" + "word " * 400 + "</p>"
        a = auditor.audit_page("https://example.com/services/a", 200, _page(body=body), "")
        b = auditor.audit_page("https://example.com/services/b", 200, _page(body=body), "")
        self.assertTrue(a["content_hash"])
        self.assertEqual(a["content_hash"], b["content_hash"])
        self.assertEqual(a["page_group"], "/services/")

    def test_thin_page_has_no_hash(self):
        r = auditor.audit_page("https://example.com/x", 200, _page(body="<h1>Hi</h1>"), "")
        self.assertEqual(r["content_hash"], "")

    def test_root_group(self):
        r = auditor.audit_page("https://example.com/", 200, _page(body="<h1>Hi</h1>"), "")
        self.assertEqual(r["page_group"], "/")


class _Handler(http.server.BaseHTTPRequestHandler):
    requests_seen = []
    pages = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        _Handler.requests_seen.append((self.path, dict(self.headers)))
        body, status = _Handler.pages.get(self.path, (b"<html><body>ok</body></html>", 200))
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_HEAD = do_GET


class TestExternalLinksAndSitemap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = DuckDBStorageEngine(os.path.join(self.tmp, "t.duckdb"), reset=True)

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass

    def test_external_check_and_broken_flag(self):
        from external_links import check_external_links

        self.db.save_page({
            "url": "https://site.test/page",
            "status_code": 200,
            "title": "Page",
            "outlinks": [
                {"url": "http://127.0.0.1:1/gone", "anchor": "gone", "rel": "dofollow", "is_internal": False},
            ],
            "image_assets": [],
        })
        self.db.stop_and_flush()
        stats = check_external_links(self.db, limit=10, workers=2, timeout=2)
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["broken"], 1)

        self.db.flag_broken_external_links()
        issues = self.db.get_connection().execute(
            "SELECT COALESCE(issues,'') FROM pages WHERE url = 'https://site.test/page'"
        ).fetchone()[0]
        self.assertIn("Broken external link", issues)

    def test_sitemap_contains_only_indexable_self_canonical_pages(self):
        good = {"url": "https://site.test/good", "status_code": 200, "is_indexable": True,
                "canonical_status": "Self-Referencing", "title": "Good"}
        broken = {"url": "https://site.test/broken", "status_code": 404, "is_indexable": False}
        noindex = {"url": "https://site.test/noindex", "status_code": 200, "is_indexable": False,
                   "canonical_status": "Self-Referencing"}
        canonicalised = {"url": "https://site.test/copy", "status_code": 200, "is_indexable": True,
                         "canonical_status": "Canonicalized"}
        orphan = {"url": "https://site.test/orphan", "status_code": 200, "is_indexable": True,
                  "canonical_status": "Self-Referencing",
                  "issues": "[Orphan] No internal links", "issue_count": 1}
        for row in (good, broken, noindex, canonicalised, orphan):
            self.db.save_page(row)
        self.db.stop_and_flush()

        out = os.path.join(self.tmp, "sitemap.xml")
        count = exporter.export_sitemap(self.db, out)
        xml = open(out, encoding="utf-8").read()
        self.assertEqual(count, 1)
        self.assertIn("https://site.test/good", xml)
        for excluded in ("/broken", "/noindex", "/copy", "/orphan"):
            self.assertNotIn(excluded, xml)
        self.assertTrue(xml.startswith("<?xml"))


class TestIssueOccurrences(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = DuckDBStorageEngine(os.path.join(self.tmp, "i.duckdb"), reset=True)

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass

    def test_rebuild_gives_issue_level_counts(self):
        self.db.save_page({"url": "https://s.test/a", "status_code": 200,
                           "issues": "[Error] Missing title; [Warning] Missing canonical tag",
                           "issue_count": 2, "page_group": "/a"})
        self.db.save_page({"url": "https://s.test/b", "status_code": 200,
                           "issues": "[Error] Missing title", "issue_count": 1,
                           "page_group": "/b"})
        self.db.stop_and_flush()
        self.db.rebuild_issue_index()

        summary = {issue: count for _sev, issue, count in self.db.get_issue_summary()}
        self.assertEqual(summary["Missing title"], 2)
        self.assertEqual(summary["Missing canonical tag"], 1)

        urls = self.db.get_urls_for_issue("Missing title", "Error")
        self.assertEqual(sorted(urls), ["https://s.test/a", "https://s.test/b"])


class TestCrawlerAuthAndHeaders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Handler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        _Handler.pages = {"/": (b'<html><head><title>Auth page title long enough ok</title></head>'
                                b'<body><h1>Hi</h1></body></html>', 200)}
        _Handler.requests_seen = []
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def test_basic_auth_and_custom_headers_are_sent(self):
        tmp = tempfile.mkdtemp()
        db = DuckDBStorageEngine(os.path.join(tmp, "a.duckdb"), reset=True)
        _Handler.requests_seen = []
        thread = crawler.crawl(
            f"http://127.0.0.1:{self.port}/", 5, 1, False, 2, db, None,
            lambda total, stopped: None,
            {"crawl_delay": 0, "user_agent": "TestUA/1.0",
             "basic_auth_user": "alice", "basic_auth_pass": "s3cret",
             "custom_headers": "X-Audit: 1\nX-Second: two",
             "per_host_concurrency": 1},
        )
        thread.join(timeout=30)
        db.stop_and_flush()
        db.close()

        self.assertTrue(_Handler.requests_seen, "server saw no requests")
        headers = _Handler.requests_seen[0][1]
        expected = "Basic " + base64.b64encode(b"alice:s3cret").decode()
        self.assertEqual(headers.get("Authorization"), expected)
        self.assertEqual(headers.get("X-Audit"), "1")
        self.assertEqual(headers.get("X-Second"), "two")
        self.assertEqual(headers.get("User-Agent"), "TestUA/1.0")


class TestSettingsSchema(unittest.TestCase):
    def test_defaults_cover_new_crawl_options(self):
        for key in ("verify_ssl", "request_timeout", "respect_nofollow", "fetch_image_sizes",
                    "basic_auth_user", "basic_auth_pass", "cookie_header", "custom_headers",
                    "proxy_url", "per_host_concurrency", "check_external_links"):
            self.assertIn(key, DEFAULTS, f"missing default for {key}")


if __name__ == "__main__":
    unittest.main()
