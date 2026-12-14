"""
tests/test_html_report.py
The interactive HTML report (boost_it/reports/html_report.py): what it counts,
what it shows per page, that crawled text cannot inject markup, and the
printable (PDF) layout.
"""

import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database import DuckDBStorageEngine
from boost_it.reports import html_report as hr

SITE = "https://site.example"


def _page(path, status=200, title=None, issues="", **extra):
    # Unique titles by default: shared ones are (rightly) reported as duplicates.
    if title is None:
        title = f"A normal page title for testing {path}"
    row = {"url": SITE + path, "status_code": status, "title": title, "issues": issues,
           "issue_count": len([p for p in issues.split("; ") if p]), "word_count": 500,
           "crawl_depth": 1, "is_indexable": True}
    row.update(extra)
    return row


class _ReportBase(unittest.TestCase):
    pages = []

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = DuckDBStorageEngine(os.path.join(self.tmp, "r.duckdb"), reset=True)
        for p in self.pages:
            self.db.save_page(p)
        self.db.stop_and_flush()
        with self.db.get_connection() as conn:
            self.data = hr.collect_report_data(conn)

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass

    def render(self, printable=False):
        return hr.render_report(self.data, domain="site.example", generated="now", score=70,
                                grade="Fair", breakdown=["Pages with errors: 20%"],
                                version="test", printable=printable)

    def issue(self, title):
        return next(i for i in self.data["issues"] if i["title"] == title)


class TestCounts(_ReportBase):
    pages = [
        _page("/", title="Home"),                                   # healthy
        _page("/long", title="T" * 70, issues="[Warning] Title too long (>60)"),
        _page("/thin", issues="[Notice] Low word count (<300)", word_count=120),  # notice only: healthy
        _page("/gone", status=404, title="", issues="[Error] HTTP 404"),
        _page("/old", status=301, title="", issues="[Notice] Redirect -> https://site.example/new",
              redirect_url=SITE + "/new"),
        _page("/private", issues="[Notice] Page is noindex", meta_robots="noindex, follow",
              is_indexable=False),
    ]

    def test_page_states(self):
        self.assertEqual(self.data["state_counts"],
                         {"healthy": 2, "issues": 1, "redirect": 1, "blocked": 1, "broken": 1})
        self.assertEqual(self.data["total_pages"], 6)

    def test_totals_are_pages_per_severity(self):
        self.assertEqual(self.data["totals"], {"Error": 1, "Warning": 1, "Notice": 3})

    def test_issues_sorted_errors_first(self):
        sevs = [i["severity"] for i in self.data["issues"]]
        self.assertEqual(sevs, sorted(sevs, key=hr.SEVERITIES.index))

    def test_passed_checks_exclude_found_issues(self):
        passed = {c["title"] for c in self.data["passed"]}
        self.assertIn("Missing title tag", passed)
        self.assertNotIn("Title too long", passed)
        self.assertNotIn("Pages returning a 4xx or 5xx status", passed)
        self.assertNotIn("Low word count", passed)
        # External links were never checked in this crawl, so no claim either way.
        self.assertNotIn("Broken external links", passed)

    def test_evidence_says_what_triggered_the_issue(self):
        long_ev = self.issue("Title too long")["rows"][0][1]
        self.assertIn("T" * 70, long_ev)
        self.assertIn("70 chars", long_ev)
        self.assertEqual(self.issue("Low word count")["rows"][0][1], "120 words")
        self.assertEqual(self.issue("Redirect")["rows"][0][1], ("link", SITE + "/new", "→ "))

    def test_overview_links_point_at_rendered_issues(self):
        html = self.render()
        targets = set(re.findall(r"data-issue='(issue-\d+)'", html))
        self.assertTrue(targets)
        for t in targets:
            self.assertIn(f"id='{t}'", html)

    def test_http_errors_are_crawlability(self):
        self.assertEqual(self.issue("HTTP 404")["category"], "Crawlability")


class TestLiveDuplicates(_ReportBase):
    # Not finalised, so pages.issues carries no "Duplicate title tag" yet.
    pages = [_page("/a", title="Same title on two pages here"),
             _page("/b", title="Same title on two pages here"),
             _page("/c", title="A different and unique title")]

    def test_duplicates_derived_when_not_tagged(self):
        dup = self.issue("Duplicate title tag")
        self.assertEqual(dup["severity"], "Error")
        self.assertEqual(sorted(p["url"] for p, _e in dup["rows"]), [SITE + "/a", SITE + "/b"])
        self.assertEqual(self.data["state_counts"]["issues"], 2)


class TestEscaping(_ReportBase):
    pages = [
        _page("/a'onmouseover='alert(1)'x", status=404, title="", issues="[Error] HTTP 404"),
        _page("/x<script>alert(1)</script>", title="x<b>t</b>\"'",
              issues="[Error] <img src=x onerror=alert(2)>; [Warning] Title too long (>60)"),
    ]

    def test_crawled_text_cannot_inject_markup(self):
        for printable in (False, True):
            html = self.render(printable)
            self.assertNotIn("<script>alert", html)
            self.assertNotIn("'onmouseover=", html)
            self.assertNotIn("<img src=x", html)
            self.assertNotIn("<b>t</b>", html)
            self.assertIn("&lt;script&gt;", html)
            self.assertEqual(html.count("<script"), 0 if printable else 1)


class TestPrintable(_ReportBase):
    pages = [_page(f"/p{i}", issues="[Warning] Missing meta description") for i in range(70)]

    def test_printable_expands_and_caps(self):
        html = self.render(printable=True)
        block = html[html.index("Missing meta description</span>"):]
        block = block[: block.index("</details>")]
        self.assertEqual(block.count("<tr class='r'"), hr.PRINT_ISSUE_ROW_CAP)
        self.assertIn("Showing the first 50 of 70 rows", block)
        self.assertRegex(html, r"<details class='issue warn'[^>]* open>")

    def test_interactive_keeps_every_row(self):
        html = self.render()
        block = html[html.index("Missing meta description</span>"):]
        block = block[: block.index("</details>")]
        self.assertEqual(block.count("<tr class='r'"), 70)
        self.assertNotIn(" open>", block[:400])


if __name__ == "__main__":
    unittest.main()
