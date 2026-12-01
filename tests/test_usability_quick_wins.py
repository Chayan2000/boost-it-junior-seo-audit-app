"""
tests/test_usability_quick_wins.py
Regression tests for the usability quick wins:
  - Issues & Overview keeps each severity heading directly above its own cards
  - a crawl where no page got an HTTP response is detected as "site unreachable"
  - counts read "1 page" / "2 pages", never "1 pages"
  - the status bar shows the real app version
  - addresses typed without a scheme get http:// when local, https:// otherwise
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
from boost_it.ui.views.main_window import _plural, _with_scheme


class TestPlural(unittest.TestCase):
    def test_singular_and_plural(self):
        self.assertEqual(_plural(1, "page"), "1 page")
        self.assertEqual(_plural(0, "page"), "0 pages")
        self.assertEqual(_plural(2, "error"), "2 errors")
        self.assertEqual(_plural(1200, "row"), "1,200 rows")
        self.assertEqual(_plural(1, "URL"), "1 URL")


class TestWithScheme(unittest.TestCase):
    def test_local_addresses_get_http(self):
        for typed in ("localhost", "localhost:8000", "localhost:8000/shop?x=1",
                      "127.0.0.1:5000", "0.0.0.0:3000", "[::1]:8080",
                      "192.168.1.20", "10.0.0.5:8080", "172.16.4.2",
                      "myshop.test", "printer.local", "app.localhost:3000", "LOCALHOST:8000"):
            self.assertEqual(_with_scheme(typed), "http://" + typed, typed)

    def test_public_addresses_get_https(self):
        for typed in ("example.com", "www.example.com/blog", "staging.example.com:8443",
                      "8.8.8.8", "httpbin.org", "https-everywhere.example", "172.32.0.1"):
            self.assertEqual(_with_scheme(typed), "https://" + typed, typed)

    def test_existing_scheme_is_kept(self):
        for typed in ("http://example.com", "https://localhost:8000", "HTTP://Example.com"):
            self.assertEqual(_with_scheme(typed), typed)
        self.assertEqual(_with_scheme("  https://example.com  "), "https://example.com")

    def test_empty_input(self):
        self.assertEqual(_with_scheme(""), "")
        self.assertEqual(_with_scheme("   "), "")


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


class TestStatCardsFromStoredCrawl(_AppWithDb):
    """Broken / No Alt Text must come from the stored crawl, not only from live events."""

    def _seed(self):
        rows = [
            ("https://example.com/", 200, "[Warning] 3 image(s) missing alt text; [Notice] Low word count"),
            ("https://example.com/a", 200, "[Warning] 2 image(s) missing alt text"),
            ("https://example.com/b", 404, "[Error] HTTP 404"),
            ("https://example.com/c", 0, "[Error] Connection failed"),
            ("https://example.com/d", 200, ""),
        ]
        for url, code, issues in rows:
            self.db.save_page({"url": url, "status_code": code, "title": url,
                               "issue_count": issues.count("["), "issues": issues})
        self.db.stop_and_flush()

    def test_repository_counts(self):
        self._seed()
        self.assertEqual(PageRepository(self.db).get_broken_and_no_alt_counts(),
                         {"broken": 2, "no_alt": 5})

    def test_badge_refresh_replaces_stale_card_values(self):
        self._seed()
        # Numbers left over from an earlier live crawl (or 0 after a fresh load)
        self.app.stat_broken, self.app.stat_no_alt = 99, 99
        self.app._stat_vars["broken"].set("99")
        self.app._stat_vars["no_alt"].set("99")
        self.app._refresh_all_badges_worker()   # main thread: applies immediately
        self.assertEqual(self.app._stat_vars["broken"].get(), "2")
        self.assertEqual(self.app._stat_vars["no_alt"].get(), "5")
        self.assertEqual((self.app.stat_broken, self.app.stat_no_alt), (2, 5))
