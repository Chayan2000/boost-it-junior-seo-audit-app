"""
tests/test_usability_quick_wins.py
Regression tests for the usability quick wins:
  - Issues & Overview keeps each severity heading directly above its own cards
  - a crawl where no page got an HTTP response is detected as "site unreachable"
  - counts read "1 page" / "2 pages", never "1 pages"
  - the status bar shows the real app version
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import App
from database import DuckDBStorageEngine
from boost_it import __version__
from boost_it.repositories.page_repository import PageRepository
from boost_it.ui.views.main_window import _plural


class TestPlural(unittest.TestCase):
    def test_singular_and_plural(self):
        self.assertEqual(_plural(1, "page"), "1 page")
        self.assertEqual(_plural(0, "page"), "0 pages")
        self.assertEqual(_plural(2, "error"), "2 errors")
        self.assertEqual(_plural(1200, "row"), "1,200 rows")
        self.assertEqual(_plural(1, "URL"), "1 URL")


class _AppWithDb(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db = DuckDBStorageEngine(os.path.join(self.temp_dir, "qw.duckdb"), reset=True)
        self.app = App()
        self.app.withdraw()
        self.app.db_engine = self.db

    def tearDown(self):
        for closer in (self.app.destroy, self.db.close):
            try:
                closer()
            except Exception:
                pass
        for f in os.listdir(self.temp_dir):
            try:
                os.remove(os.path.join(self.temp_dir, f))
            except Exception:
                pass
        try:
            os.rmdir(self.temp_dir)
        except Exception:
            pass


class TestIssueGroupOrder(_AppWithDb):
    def _pack_order(self):
        headers = {id(g["header"]): "#" + g["sev"] for g in self.app._issue_group_headers.values()}
        cards = {id(d["frame"]): d["sev"] for d in self.app._issue_cards_data}
        return [headers.get(id(w)) or cards.get(id(w), "?")
                for w in self.app._issues_scroll.pack_slaves()]

    def _seed(self):
        rows = [
            ("https://example.com/a", 404, "[Error] HTTP 404"),
            ("https://example.com/b", 200, "[Warning] Missing meta description"),
            ("https://example.com/c", 200, "[Warning] Title too short (<30)"),
            ("https://example.com/d", 200, "[Notice] Low word count"),
        ]
        for url, code, issues in rows:
            self.db.save_page({"url": url, "status_code": code, "title": url[-1],
                               "issue_count": 1, "issues": issues})
        self.db.stop_and_flush()

    def test_each_heading_sits_directly_above_its_cards(self):
        self._seed()
        self.app._update_issues_dashboard(async_mode=False, force=True)
        self.assertEqual(self._pack_order(),
                         ["#Error", "Error", "#Warning", "Warning", "Warning", "#Notice", "Notice"])

    def test_order_survives_filtering_and_reset(self):
        self._seed()
        self.app._update_issues_dashboard(async_mode=False, force=True)
        self.app._set_issue_category("Meta")
        self.app._set_issue_category("All")
        self.assertEqual(self._pack_order(),
                         ["#Error", "Error", "#Warning", "Warning", "Warning", "#Notice", "Notice"])


class TestUnreachableSite(_AppWithDb):
    def test_all_failed_requests_means_unreachable(self):
        self.db.save_page({"url": "https://nowhere.invalid/", "status_code": 0,
                           "issue_count": 1, "issues": "[Error] Connection failed"})
        self.db.stop_and_flush()
        self.assertTrue(PageRepository(self.db).site_was_unreachable())

    def test_one_response_means_reachable(self):
        self.db.save_page({"url": "https://example.com/", "status_code": 200, "issue_count": 0, "issues": ""})
        self.db.save_page({"url": "https://example.com/x", "status_code": 0, "issue_count": 0, "issues": ""})
        self.db.stop_and_flush()
        self.assertFalse(PageRepository(self.db).site_was_unreachable())

    def test_empty_crawl_is_not_flagged(self):
        self.db.stop_and_flush()
        self.assertFalse(PageRepository(self.db).site_was_unreachable())


class TestVersionLabel(unittest.TestCase):
    def test_status_bar_shows_package_version(self):
        app = App()
        app.withdraw()
        try:
            texts = []
            stack = [app]
            while stack:
                w = stack.pop()
                stack.extend(w.winfo_children())
                try:
                    texts.append(str(w.cget("text")))
                except Exception:
                    pass
            self.assertIn(f"Boost It Junior v{__version__}", texts)
            self.assertNotIn("Boost It Junior v2.4", texts)
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
