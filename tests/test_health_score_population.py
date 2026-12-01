"""
tests/test_health_score_population.py
The Site Score measures every issue family over one population, "scored pages":
pages that loaded as HTML plus broken pages. Redirects and non-HTML files are
excluded from both the counts and the total.

Regression: the total used to be loaded pages only while "pages with errors" also
counted broken pages, so 3 erroring pages out of 4 loaded, plus one 404, scored as
100% of pages with errors instead of 4 of 5.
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
from boost_it.domain.health_score import compute_health_score, score_breakdown


class TestScoreInputs(unittest.TestCase):
    def test_broken_pages_are_in_the_total(self):
        stats = {"html_pages": 4, "broken": 1, "scored_errors": 4, "scored_warnings": 4,
                 "noindex": 1, "no_alt_images": 1, "no_alt_pages": 1}
        inputs = App._score_inputs(stats)
        self.assertEqual(inputs["total_pages"], 5)
        rates = {k: rate for k, _p, rate in score_breakdown(**inputs)}
        self.assertAlmostEqual(rates["errors"], 0.8)   # was clamped to 1.0
        self.assertEqual(compute_health_score(**inputs)[0], 38)

    def test_nothing_loaded_means_no_data(self):
        stats = {"html_pages": 0, "broken": 3, "scored_errors": 3, "scored_warnings": 0,
                 "noindex": 0, "no_alt_images": 0, "no_alt_pages": 0}
        self.assertEqual(compute_health_score(**App._score_inputs(stats))[1], "No Data")


class TestScoredPopulationFromCrawl(unittest.TestCase):
    def setUp(self):
        self._patches = [mock.patch.object(mw, "load_settings", lambda: {}),
                         mock.patch.object(mw, "save_settings", lambda d: None)]
        for p in self._patches:
            p.start()
        self.tmp = tempfile.mkdtemp()
        self.db = DuckDBStorageEngine(os.path.join(self.tmp, "score.duckdb"), reset=True)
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

    def test_redirects_and_files_are_left_out(self):
        rows = [
            ("https://example.com/", 200, "[Error] Duplicate title tag"),
            ("https://example.com/a", 200, "[Warning] Title too short (<30)"),
            ("https://example.com/b", 200, ""),
            ("https://example.com/gone", 404, "[Error] HTTP 404"),
            # Not scored: a redirect and a PDF, even though they carry issues
            ("https://example.com/old", 301, "[Warning] Redirect chain (2 hops)"),
            ("https://example.com/f.pdf", 200, "[Notice] Non-HTML resource; [Error] Something"),
        ]
        for url, code, issues in rows:
            self.db.save_page({"url": url, "status_code": code, "title": url,
                               "issue_count": issues.count("["), "issues": issues})
        self.db.stop_and_flush()

        stats = self.app._compute_site_stats()
        inputs = App._score_inputs(stats)
        self.assertEqual(inputs["total_pages"], 4)       # 3 loaded + 1 broken
        self.assertEqual(inputs["errors"], 2)            # "/" and the 404, not the PDF
        self.assertEqual(inputs["warnings"], 1)          # "/a", not the redirect
        for _k, _p, rate in score_breakdown(**inputs):
            self.assertLessEqual(rate, 1.0)

        self.app._update_health_score()
        self.assertTrue(self.app._health_score_var.get().strip().startswith("Site Score:"))
        self.assertIn("Pages with errors: 50% of scored pages", self.app._health_breakdown)


if __name__ == "__main__":
    unittest.main()
