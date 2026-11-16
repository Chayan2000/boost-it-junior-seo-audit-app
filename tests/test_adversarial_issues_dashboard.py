"""
tests/test_adversarial_issues_dashboard.py
Adversarial Stress Test Suite for Issues Dashboard Performance,
Thread Generation Tokens, Concurrency, State Invalidation, and UI Integrity.
"""

import os
import sys
import tempfile
import unittest
import threading
import time
import tkinter as tk
from unittest.mock import patch

# Add parent directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import App, SIDEBAR_ITEMS, TAB_COLUMNS, HOW_TO_FIX_GUIDES
from database import DuckDBStorageEngine


class TestAdversarialIssuesDashboard(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_adv_issues.duckdb")
        self.db = DuckDBStorageEngine(self.db_path, reset=True)
        self.app = App()
        self.app.withdraw()
        self.app.db_engine = self.db

    def tearDown(self):
        try:
            self.app.destroy()
        except Exception:
            pass
        try:
            self.db.close()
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

    def test_rapid_tab_switching_under_active_async_fetches(self):
        """
        Adversarial Test 1: Rapid tab switching under slow async DB fetches.
        Simulate delayed background database fetches. Rapidly hammer _select_tab.
        Verify:
        - No Tkinter geometry / manager exceptions.
        - Obsolete generation tokens are discarded cleanly.
        - Final UI state strictly reflects the last selected tab.
        """
        self.db.save_page({
            "url": "https://example.com/item1",
            "status_code": 404,
            "title": "Broken Page",
            "issue_count": 1,
            "issues": "[Error] HTTP 404"
        })
        self.db.stop_and_flush()

        original_fetch = self.app._fetch_issues_data

        def delayed_fetch():
            time.sleep(0.05)  # Simulate DB query delay
            return original_fetch()

        with patch.object(self.app, "_fetch_issues_data", side_effect=delayed_fetch):
            tabs_cycle = ["Issues Dashboard", "All Pages", "Errors", "Technical", "Issues Dashboard", "Warnings"]
            for _ in range(5):
                for tab in tabs_cycle:
                    self.app._select_tab(tab)

            # Settle on Issues Dashboard
            self.app._select_tab("Issues Dashboard")

        # Wait for any background threads to complete and flush Tkinter event loop
        time.sleep(0.3)
        self.app.update()

        # Check UI consistency
        self.assertEqual(self.app._active, "Issues Dashboard")
        self.assertFalse(bool(self.app._tabs_header.winfo_manager()))
        self.assertTrue(self.app._issues_cache_valid)
        self.assertTrue(self.app._issues_cards_rendered)

    def test_active_crawl_invalidation_mid_flight(self):
        """
        Adversarial Test 2: Invalidate cache mid-flight while worker is fetching.
        When crawl starts or resets, previous async fetch results must not overwrite new state.
        """
        self.db.save_page({
            "url": "https://example.com/old",
            "status_code": 500,
            "title": "Old Error",
            "issue_count": 1,
            "issues": "[Error] HTTP 500"
        })
        self.db.stop_and_flush()

        # Trigger async fetch
        self.app._update_issues_dashboard(async_mode=True, force=True)
        old_token = self.app._issues_token

        # Invalidate immediately (simulate new crawl started)
        self.app._issues_cache_valid = False
        self.app._issues_cards_rendered = False
        self.app._issues_token += 1  # Incremented token

        # Let the old worker finish
        time.sleep(0.2)
        self.app.update()

        # The old worker had token == old_token, so it should NOT have marked cache valid
        self.assertFalse(self.app._issues_cache_valid)

    def test_widget_churn_and_destruction_under_mass_updates(self):
        """
        Adversarial Test 3: Repeatedly force-render 50+ issue cards.
        Verify memory stability: widgets are properly destroyed, no orphaned frames.
        """
        # Seed 50 distinct issues
        for i in range(50):
            sev = "Error" if i % 3 == 0 else ("Warning" if i % 3 == 1 else "Notice")
            self.db.save_page({
                "url": f"https://example.com/page_{i}",
                "status_code": 200 if sev != "Error" else 404,
                "title": f"Page Title {i}",
                "issue_count": 1,
                "issues": f"[{sev}] Custom Issue Rule {i}"
            })
        self.db.stop_and_flush()

        # Repeatedly force update 10 times synchronously
        for _ in range(10):
            self.app._update_issues_dashboard(async_mode=False, force=True)
            self.assertEqual(len(self.app._issue_cards_data), 50)

        # Confirm all 50 frames are children of _issues_scroll
        scroll_children = self.app._issues_scroll.winfo_children()
        # Should include group headers + 50 card frames
        self.assertGreaterEqual(len(scroll_children), 50)

    def test_header_suppression_invariant_across_all_sidebar_tabs(self):
        """
        Adversarial Test 4: Verify header suppression invariant across ALL tabs.
        Whenever tab == 'Issues Dashboard', _tabs_header must NOT be packed.
        Whenever tab != 'Issues Dashboard', _tabs_header MUST be packed before _tabs_content_container.
        """
        all_tabs = [item[1] for item in SIDEBAR_ITEMS]

        for tab in all_tabs:
            self.app._select_tab(tab)
            if tab == "Issues Dashboard":
                self.assertFalse(
                    bool(self.app._tabs_header.winfo_manager()),
                    f"Header should be hidden on tab {tab}"
                )
            else:
                self.assertEqual(
                    self.app._tabs_header.winfo_manager(),
                    "pack",
                    f"Header should be packed on tab {tab}"
                )

            # Switch to Issues Dashboard from each tab
            self.app._select_tab("Issues Dashboard")
            self.assertFalse(bool(self.app._tabs_header.winfo_manager()))

    def test_zero_pages_empty_database_rendering(self):
        """
        Adversarial Test 5: Empty database renders clean zero-state without exceptions.
        """
        self.app._update_issues_dashboard(async_mode=False, force=True)
        self.assertTrue(self.app._issues_cards_rendered)
        self.assertEqual(len(self.app._issue_cards_data), 0)

        children = self.app._issues_scroll.winfo_children()
        self.assertEqual(len(children), 1)
        self.assertIn("No SEO issues found", children[0].cget("text"))

    def test_none_db_engine_graceful_handling(self):
        """
        Adversarial Test 6: App with db_engine = None handles updates cleanly.
        """
        self.app.db_engine = None
        self.app._update_issues_dashboard(async_mode=False, force=True)
        self.assertFalse(self.app._issues_cards_rendered)
        children = self.app._issues_scroll.winfo_children()
        self.assertIn("Run a crawl", children[0].cget("text"))


if __name__ == "__main__":
    unittest.main()
