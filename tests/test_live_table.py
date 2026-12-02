"""
tests/test_live_table.py
The open table fills in while a crawl runs, merged in place so the user's
ticked rows, selection and scroll position survive each refresh.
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

TICK, BOX = "☑", "☐"


def page(url, title="T", code=200, issues=""):
    return {"url": url, "status_code": code, "title": title,
            "issue_count": issues.count("["), "issues": issues}


class _Base(unittest.TestCase):
    def setUp(self):
        self._patches = [mock.patch.object(mw, "load_settings", lambda: {}),
                         mock.patch.object(mw, "save_settings", lambda d: None)]
        for p in self._patches:
            p.start()
        self.tmp = tempfile.mkdtemp()
        self.db = DuckDBStorageEngine(os.path.join(self.tmp, "live.duckdb"), reset=True)
        self.app = App()
        self.app.withdraw()
        self.app.db_engine = self.db
        self.app._select_tab("All Pages")
        self.tree = self.app._trees["All Pages"]

    def tearDown(self):
        for closer in (self.app.destroy, self.db.close):
            try:
                closer()
            except Exception:
                pass
        for p in reversed(self._patches):
            p.stop()

    def urls(self):
        return [str(self.tree.item(i, "values")[0]) for i in self.tree.get_children()]

    def rows(self, *urls):
        return [{"url": u, "status_code": 200, "title": "T", "issues": ""} for u in urls]


class TestMerge(_Base):
    def test_inserts_in_order_into_an_empty_table(self):
        self.app._merge_rows_into_tree(self.tree, "All Pages", self.rows("/a", "/b", "/c"))
        self.assertEqual(self.urls(), ["/a", "/b", "/c"])

    def test_keeps_tick_and_selection_while_rows_arrive_around_it(self):
        self.app._merge_rows_into_tree(self.tree, "All Pages", self.rows("/b", "/d"))
        iid_d = self.tree.get_children()[1]
        self.tree.item(iid_d, text=TICK)
        self.tree.selection_set(iid_d)

        self.app._merge_rows_into_tree(self.tree, "All Pages", self.rows("/a", "/b", "/c", "/d", "/e"))
        self.assertEqual(self.urls(), ["/a", "/b", "/c", "/d", "/e"])
        self.assertEqual(self.tree.get_children()[3], iid_d, "same item reused, not recreated")
        self.assertEqual(self.tree.item(iid_d, "text"), TICK)
        self.assertEqual(self.tree.selection(), (iid_d,))
        self.assertEqual(self.tree.item(self.tree.get_children()[0], "text"), BOX)

    def test_updates_changed_values_and_removes_vanished_rows(self):
        self.app._merge_rows_into_tree(self.tree, "All Pages", self.rows("/a", "/b"))
        changed = [{"url": "/a", "status_code": 404, "title": "Gone", "issues": "[Error] HTTP 404"}]
        self.app._merge_rows_into_tree(self.tree, "All Pages", changed)
        self.assertEqual(self.urls(), ["/a"])
        values = [str(v) for v in self.tree.item(self.tree.get_children()[0], "values")]
        self.assertIn("404", values)
        self.assertEqual(self.tree.item(self.tree.get_children()[0], "tags"), ("err",))

    def test_repeated_rows_are_kept_apart(self):
        tree = self.app._trees["Internal Links"]
        link = {"source_url": "/a", "target_url": "/b", "anchor_text": "x", "rel": ""}
        self.app._merge_rows_into_tree(tree, "Internal Links", [link, dict(link)])
        first = tree.get_children()
        tree.item(first[1], text=TICK)
        self.app._merge_rows_into_tree(tree, "Internal Links", [link, dict(link), dict(link)])
        kids = tree.get_children()
        self.assertEqual(len(kids), 3)
        self.assertEqual(kids[:2], first)
        self.assertEqual(tree.item(kids[1], "text"), TICK)


class TestLiveRefresh(_Base):
    def test_fills_from_the_database_while_crawling(self):
        self.app._is_crawl = True
        self.db.save_page(page("https://e.com/a"))
        self.db.save_page(page("https://e.com/b"))
        self.db.stop_and_flush()
        self.app._live_refresh("All Pages", self.tree, sync=True)
        self.assertEqual(len(self.tree.get_children()), 2)
        self.assertEqual(self.app._row_count_var.get().strip(), "(2 rows so far)")
        self.app._is_crawl = False

    def test_a_newer_full_reload_wins(self):
        self.app._is_crawl = True
        self.db.save_page(page("https://e.com/a"))
        self.db.stop_and_flush()
        from boost_it.repositories.page_repository import PageRepository
        orig = PageRepository.fetch_pages_for_tab

        def fetch_then_user_searches(repo, *a, **k):
            rows = orig(repo, *a, **k)
            self.app._search_token = getattr(self.app, "_search_token", 0) + 1   # e.g. a new search
            return rows
        with mock.patch.object(PageRepository, "fetch_pages_for_tab", fetch_then_user_searches):
            self.app._live_refresh("All Pages", self.tree, sync=True)
        self.assertEqual(self.tree.get_children(), ())
        self.assertFalse(self.app._live_table_busy)
        self.app._is_crawl = False

    def test_timer_runs_only_while_crawling(self):
        self.app._is_crawl = False
        self.app._start_live_table()
        self.assertIsNone(self.app._live_table_job)
        self.app._is_crawl = True
        self.app._start_live_table()
        self.assertIsNotNone(self.app._live_table_job)
        self.app._is_crawl = False
        self.app._live_table_tick()                       # crawl ended: no reschedule
        self.assertIsNone(self.app._live_table_job)

    def test_paused_crawl_does_not_query(self):
        self.app._is_crawl, self.app._is_paused = True, True
        with mock.patch.object(self.app, "_live_refresh") as refresh:
            self.app._live_table_tick()
            refresh.assert_not_called()
        self.app._is_crawl, self.app._is_paused = False, False


if __name__ == "__main__":
    unittest.main()
