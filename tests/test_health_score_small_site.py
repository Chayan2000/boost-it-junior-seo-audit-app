"""
tests/test_health_score_small_site.py
A tiny site with one real on-page error must not be labelled "Critical".

Regression (17 Dec 2026, hotelplatinum.co.in, 3 pages): one duplicate title pair
(2 of 3 pages) plus warnings on every page scored 45/100 "Critical", because
on-page issues were scored as a share of only 3 pages. On-page families are now
measured over at least SMALL_SITE_FLOOR pages; broken pages and noindex are not.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from boost_it.domain.health_score import (
    SMALL_SITE_FLOOR, compute_health_score, score_breakdown)


class TestSmallSiteScore(unittest.TestCase):
    def test_hotel_platinum_is_not_critical(self):
        # 3 scored pages, 2 with an on-page error, 3 with warnings, nothing broken.
        score, grade, _ = compute_health_score(
            errors=2, warnings=3, noindex_count=0, no_alt=0, total_pages=3,
            no_alt_pages=0, broken=0)
        self.assertEqual((score, grade), (59, "Needs Work"))

    def test_shown_rates_stay_true(self):
        rows = {k: rate for k, _p, rate in score_breakdown(
            errors=2, warnings=3, noindex_count=0, no_alt=0, total_pages=3,
            no_alt_pages=0, broken=0)}
        self.assertAlmostEqual(rows["errors"], 2 / 3)
        self.assertAlmostEqual(rows["warnings"], 1.0)

    def test_broken_pages_are_not_damped(self):
        # Every page of a 3-page site is broken: same as before the change.
        self.assertEqual(
            compute_health_score(errors=3, warnings=0, noindex_count=0, no_alt=0,
                                 total_pages=3, no_alt_pages=0, broken=3)[0], 55)

    def test_noindex_is_not_damped(self):
        self.assertEqual(
            compute_health_score(errors=0, warnings=0, noindex_count=3, no_alt=0,
                                 total_pages=3, no_alt_pages=0, broken=0)[0], 80)

    def test_sites_at_or_above_floor_unchanged(self):
        # www.ostroinn.com: 8 scored pages, warnings on all of them.
        self.assertEqual(
            compute_health_score(errors=0, warnings=8, noindex_count=0, no_alt=0,
                                 total_pages=8, no_alt_pages=0, broken=0),
            (75, "Needs Work", "#F59E0B"))
        for total in (SMALL_SITE_FLOOR, 50, 8000):
            for errs in (0, 1, total):
                old = compute_health_score(errs, total, 0, 0, total, no_alt_pages=total)
                new = compute_health_score(errs, total, 0, 0, total,
                                           no_alt_pages=total, broken=0)
                self.assertEqual(old, new)

    def test_without_broken_count_errors_keep_true_share(self):
        # Callers that don't pass `broken` get error pages undamped.
        self.assertEqual(
            compute_health_score(errors=2, warnings=0, noindex_count=0, no_alt=0,
                                 total_pages=3, no_alt_pages=0)[0], 70)

    def test_small_site_with_everything_wrong_is_still_critical(self):
        # 3 pages, every page with on-page errors, warnings and images without alt.
        self.assertEqual(
            compute_health_score(errors=3, warnings=3, noindex_count=0, no_alt=9,
                                 total_pages=3, no_alt_pages=3, broken=0)[1], "Critical")


if __name__ == "__main__":
    unittest.main()
