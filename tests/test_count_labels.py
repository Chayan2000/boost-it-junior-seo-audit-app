"""
tests/test_count_labels.py
Every number on screen says what it counts:
  - stat cards show a unit ("1 page", "4 pages", "2 images")
  - the status bar says Complete / Stopped / Loaded audit and counts pages with issues
    (not pages-with-errors + -warnings + -notices added together)
  - the site-wide HTTP status line says "broken", matching the Broken card
  - Issues & Overview headings count issue types
  - the Site Score shows its biggest drag; the badge is set in one place
  - every sidebar number is explained in its tooltip
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import boost_it.ui.views.main_window as mw
from main import App
from database import DuckDBStorageEngine
from boost_it.ui.help_text import NAV_BADGE_HELP, NAV_BADGE_SKIP


class _Base(unittest.TestCase):
    def setUp(self):
        self._patches = [mock.patch.object(mw, "load_settings", lambda: {}),
                         mock.patch.object(mw, "save_settings", lambda d: None)]
        for p in self._patches:
            p.start()
        self.tmp = tempfile.mkdtemp()
        self.db = DuckDBStorageEngine(os.path.join(self.tmp, "labels.duckdb"), reset=True)
        self.app = App()
        self.app.withdraw()
        self.app.db_engine = self.db

    def tearDown(self):
        for closer in (self.app.destroy, self.db.close):
            try:
                closer()
            except Exception:
                pass
        for p in reversed(self._patches):
            p.stop()

    def seed(self):
        rows = [
            ("https://example.com/", 200, "[Warning] Title too short (<30); [Notice] Low word count"),
            ("https://example.com/a", 200, "[Error] Duplicate title tag; [Warning] Missing meta description"),
            ("https://example.com/b", 404, "[Error] HTTP 404"),
            ("https://example.com/c", 200, ""),
        ]
        for url, code, issues in rows:
            self.db.save_page({"url": url, "status_code": code, "title": url,
                               "issue_count": issues.count("["), "issues": issues})
        self.db.stop_and_flush()


class TestStatCardUnits(_Base):
    def test_units_follow_the_number(self):
        labels = {}

        def find(widget):
            for c in widget.winfo_children():
                try:
                    t = c.cget("text")
                except Exception:
                    t = None
                if t in ("page", "pages", "image", "images"):
                    labels.setdefault(t, 0)
                    labels[t] += 1
                find(c)
        self.app._stat_vars["pages"].set("1")
        self.app._stat_vars["no_alt"].set("2")
        find(self.app)
        self.assertEqual(labels.get("page"), 1)      # "1 page"
        self.assertEqual(labels.get("images"), 1)    # "2 images"
        self.assertEqual(labels.get("pages"), 4)     # the four other cards at 0


class TestStatusBar(_Base):
    def test_summary_counts_pages_with_issues(self):
        self.seed()
        self.app._result_prefix = "Complete —"
        self.app._refresh_all_badges_worker()
        self.assertEqual(self.app.prog_label.cget("text"),
                         "Complete — 4 pages crawled  ·  3 with issues")

    def test_loaded_and_stopped_prefixes(self):
        self.app._loading_audit = True
        self.app._finish(4, stopped=True)
        self.assertTrue(self.app.prog_label.cget("text").startswith("Loaded audit — 4 pages"))
        self.app._finish(1, stopped=True)
        self.assertEqual(self.app.prog_label.cget("text"), "Stopped — 1 page crawled")
        self.app._finish(5, stopped=False)
        self.assertEqual(self.app.prog_label.cget("text"), "Complete — 5 pages crawled")

    def test_unreachable_message_is_not_overwritten(self):
        self.seed()
        self.app._result_prefix = "Complete —"
        self.app._site_unreachable = True
        self.app.prog_label.config(text="Site unreachable — no pages could be loaded")
        self.app._refresh_all_badges_worker()
        self.assertEqual(self.app.prog_label.cget("text"), "Site unreachable — no pages could be loaded")

    def test_http_status_line_says_broken(self):
        text = App._status_summary_text({"ok": 4, "redir": 1, "err": 1})
        self.assertEqual(text, "Site HTTP status:  4 OK  ·  1 redirect  ·  1 broken")


class TestIssueHeadings(_Base):
    def test_label(self):
        self.assertEqual(App._issue_group_label("ERRORS", 3), "ERRORS · 3 issue types")
        self.assertEqual(App._issue_group_label("NOTICES", 1), "NOTICES · 1 issue type")

    def test_rendered_headings(self):
        self.seed()
        self.app._update_issues_dashboard(async_mode=False, force=True)
        texts = {g["sev"]: g["label"].cget("text") for g in self.app._issue_group_headers.values()}
        self.assertEqual(texts["Error"], "ERRORS · 2 issue types")
        self.assertEqual(texts["Notice"], "NOTICES · 1 issue type")


class TestScoreDisplay(_Base):
    def test_score_has_main_drag_caption(self):
        self.seed()
        self.app._update_health_score()
        self.assertTrue(self.app._health_score_var.get().strip().startswith("Site Score:"))
        self.assertTrue(self.app._score_caption_var.get().startswith("Main drag: "))
        self.assertNotIn("%", self.app._score_caption_var.get())

    def test_clear_resets_badge_and_caption(self):
        self.app._set_score_display("  Site Score: 50/100  Needs Work  ", bg="#F59E0B", caption="Main drag: x")
        self.app._clear_audit()
        self.assertEqual(self.app._health_score_var.get(), "")
        self.assertEqual(self.app._score_caption_var.get(), "")


class TestSidebarNumbers(_Base):
    def test_every_sidebar_number_is_explained(self):
        missing = [v for v in self.app._badge_vars if v not in NAV_BADGE_HELP and v not in NAV_BADGE_SKIP]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()


class TestClearResetsStatusLine(_Base):
    def test_http_status_line_cleared(self):
        self.app._status_counts_var.set("Site HTTP status:  4 OK  ·  0 redirects  ·  1 broken")
        self.app._clear_audit()
        self.assertEqual(self.app._status_counts_var.get(), "")
