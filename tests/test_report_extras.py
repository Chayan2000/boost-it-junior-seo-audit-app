"""
tests/test_report_extras.py
Client-ready extras in the HTML / PDF report: the "Prepared for" client name,
the PDF cover page, hiding the Boost It Junior footer credit and the
plain-English summary at the top. Built from hand-made report data, so these
tests need no crawl database.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from boost_it.reports import html_report as hr


def _page(path, issues=(), status=200):
    return {"id": path, "url": "https://site.example" + path, "status": status,
            "title": f"Title {path}", "word_count": 400, "depth": 1, "response_ms": 120,
            "redirect_url": "", "canonical": "", "meta_description": "", "noindex": False,
            "inlinks": 1, "issues": list(issues),
            "state": "issues" if any(s != "Notice" for s, _t in issues) else "healthy"}


def _issue(sev, title, guide_key, pages):
    return {"severity": sev, "title": title, "category": "Meta", "guide_key": guide_key,
            "rows": [(p, "") for p in pages], "pages": len(pages), "share": 0}


def _data():
    a = _page("/a", [("Error", "Missing title tag"), ("Warning", "Missing meta description")])
    b = _page("/b", [("Warning", "Missing meta description")])
    c = _page("/c", [("Notice", "Low word count")])
    d = _page("/d")
    issues = [_issue("Error", "Missing title tag", "missing_title", [a]),
              _issue("Warning", "Missing meta description", "missing_desc", [a, b]),
              _issue("Notice", "Low word count", "thin_content", [c])]
    return {"pages": [a, b, c, d], "issues": issues, "passed": [],
            "state_counts": {"healthy": 2, "issues": 2, "redirect": 0, "blocked": 0, "broken": 0},
            "categories": [], "totals": {"Error": 1, "Warning": 2, "Notice": 1}, "total_pages": 4}


def _render(data=None, **kw):
    args = dict(domain="site.example", generated="17 December 2026, 10:00", score=62,
                grade="Needs Work", version="9.9.9")
    args.update(kw)
    return hr.render_report(data or _data(), **args)


class TestClientName(unittest.TestCase):
    def test_header_shows_prepared_for(self):
        html = _render(client_name="Hotel Platinum", agency_name="Acme SEO")
        self.assertIn("Prepared for Hotel Platinum", html)
        self.assertIn("Prepared by Acme SEO", html)

    def test_no_client_line_when_empty(self):
        self.assertNotIn("Prepared for", _render())

    def test_client_name_is_escaped(self):
        html = _render(client_name="<script>alert(1)</script>", printable=True)
        self.assertNotIn("<script>alert(1)", html)
        self.assertIn("&lt;script&gt;", html)


class TestCover(unittest.TestCase):
    def test_cover_only_in_printable(self):
        self.assertNotIn("class='cover'", _render(client_name="Hotel Platinum"))
        pdf = _render(client_name="Hotel Platinum", agency_name="Acme SEO",
                      logo_src="data:image/png;base64,AAAA", printable=True)
        cover = pdf[pdf.index("<section class='cover'"):pdf.index("</section>", pdf.index("<section class='cover'"))]
        for text in ("site.example", "Prepared for <b>Hotel Platinum</b>", "Acme SEO",
                     "17 December 2026, 10:00", "62", "Needs Work", "cv-logo"):
            self.assertIn(text, cover)

    def test_cover_comes_first(self):
        pdf = _render(printable=True)
        self.assertLess(pdf.index("class='cover'"), pdf.index('<header class="top">'))


class TestFooterCredit(unittest.TestCase):
    def test_credit_shown_by_default(self):
        self.assertIn("Boost It Junior v9.9.9", _render(agency_name="Acme SEO"))

    def test_credit_hidden(self):
        html = _render(agency_name="Acme SEO", hide_credit=True)
        footer = html[html.index("<footer>"):html.index("</footer>")]
        self.assertNotIn("Boost It Junior", footer)
        self.assertIn("Acme SEO", footer)
        self.assertIn("17 December 2026", footer)

    def test_credit_hidden_without_agency(self):
        html = _render(hide_credit=True)
        footer = html[html.index("<footer>"):html.index("</footer>")]
        self.assertNotIn("Boost It Junior", footer)


class TestSummary(unittest.TestCase):
    def test_summary_text(self):
        s = hr.executive_summary(_data(), 62, "Needs Work", "site.example")
        self.assertEqual(s["headline"], "site.example scores 62/100 (Needs Work).")
        self.assertIn("2 of them (50%) have at least one error or warning", s["status"])
        self.assertEqual([t["title"] for t in s["top"]],
                         ["Missing title tag", "Missing meta description", "Low word count"])
        self.assertEqual(s["top"][1]["where"], "on 2 pages (50%)")
        self.assertTrue(s["top"][0]["why"].endswith("."))

    def test_summary_links_to_issue(self):
        html = _render()
        self.assertIn("Fix these first", html)
        self.assertIn("href='#issue-1'", html[html.index("card summary"):])

    def test_summary_without_issues(self):
        data = _data()
        data["issues"] = []
        for p in data["pages"]:
            p["issues"] = []
        s = hr.executive_summary(data, 100, "Excellent", "site.example")
        self.assertIn("found no errors or warnings", s["status"])
        self.assertEqual(s["top"], [])
        self.assertNotIn("Fix these first", _render(data))


if __name__ == "__main__":
    unittest.main()
