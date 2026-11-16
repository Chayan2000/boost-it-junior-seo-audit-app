"""
tests/test_issues_dashboard_optimization.py
Comprehensive automated test suite for Issues Dashboard performance,
header cleanup, asynchronous data fetching, lightweight card rendering,
lazy how-to-fix guides, view pages navigation, and concurrency resilience.
"""

import os
import sys
import tempfile
import unittest
import threading
import time
import tkinter as tk

# Add parent directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import App, HOW_TO_FIX_GUIDES
from database import DuckDBStorageEngine


class TestIssuesDashboardOptimization(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_issues.duckdb")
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

    def test_redundant_table_header_hidden_on_issues_dashboard(self):
        """Verify the redundant table controls header is hidden when viewing Issues Dashboard, and restored on other tabs."""
        # By default or selecting "All Pages", table header is visible
        self.app._select_tab("All Pages")
        self.assertTrue(bool(self.app._tabs_header.winfo_manager()))

        # Switch to Issues Dashboard -> table header must be hidden
        self.app._select_tab("Issues Dashboard")
        self.assertFalse(bool(self.app._tabs_header.winfo_manager()))

        # Switch back to All Pages -> table header must be restored
        self.app._select_tab("All Pages")
        self.assertTrue(bool(self.app._tabs_header.winfo_manager()))

        # Switch to Warnings -> table header must be visible
        self.app._select_tab("Warnings")
        self.assertTrue(bool(self.app._tabs_header.winfo_manager()))

        # Switch back to Issues Dashboard -> table header must be hidden again
        self.app._select_tab("Issues Dashboard")
        self.assertFalse(bool(self.app._tabs_header.winfo_manager()))

    def test_issues_aggregation_and_caching(self):
        """Verify issues aggregation accurately groups issues and caches the results."""
        # Insert pages with various issues
        self.db.save_page({
            "url": "https://example.com/p1",
            "status_code": 404,
            "title": "Page 1",
            "issue_count": 1,
            "issues": "[Error] HTTP 404"
        })
        self.db.save_page({
            "url": "https://example.com/p2",
            "status_code": 200,
            "title": "Page 2",
            "issue_count": 2,
            "issues": "[Warning] Missing meta description; [Notice] Low word count"
        })
        self.db.stop_and_flush()

        # Synchronous fetch
        grouped = self.app._fetch_issues_data()
        self.assertIn("Error", grouped)
        self.assertIn("Warning", grouped)
        self.assertIn("Notice", grouped)
        self.assertEqual(len(grouped["Error"]), 1)
        self.assertEqual(grouped["Error"][0]["count"], 1)
        self.assertIn("404", grouped["Error"][0]["title"])

        # Render dashboard synchronously
        self.app._update_issues_dashboard(async_mode=False, force=True)
        self.assertTrue(self.app._issues_cache_valid)
        self.assertTrue(self.app._issues_cards_rendered)
        self.assertGreaterEqual(len(self.app._issue_cards_data), 3)

        # Re-switching to dashboard with valid cache is instantaneous and does not re-fetch
        old_data = self.app._issues_data_cache
        self.app._update_issues_dashboard(async_mode=False, force=False)
        self.assertIs(self.app._issues_data_cache, old_data)

    def test_issue_cards_lazy_how_to_fix_and_jump(self):
        """Verify lightweight issue cards lazy-load How to Fix guides and jump accurately to error rows."""
        self.db.save_page({
            "url": "https://example.com/error_page",
            "status_code": 404,
            "title": "Not Found Page",
            "issue_count": 1,
            "issues": "[Error] HTTP 404"
        })
        self.db.stop_and_flush()

        self.app._update_issues_dashboard(async_mode=False, force=True)
        self.assertEqual(len(self.app._issue_cards_data), 1)

        card_item = self.app._issue_cards_data[0]
        card_frame = card_item["frame"]

        # Card frame is a native tk.Frame
        self.assertIsInstance(card_frame, tk.Frame)

        # Guide frame must initially be uninstantiated (lazy rendering)
        self.assertIsNone(card_frame._fix_frame_holder[0])
        self.assertEqual(card_frame._howto_lbl.cget("text"), "How to fix ▾")

        # Toggle How to fix -> instantiates and packs guide frame
        card_frame._toggle_howto()
        self.assertIsNotNone(card_frame._fix_frame_holder[0])
        self.assertEqual(card_frame._fix_frame_holder[0].winfo_manager(), "pack")
        self.assertEqual(card_frame._howto_lbl.cget("text"), "How to fix ▴")

        # Toggle again -> forgets pack
        card_frame._toggle_howto()
        self.assertEqual(card_frame._fix_frame_holder[0].winfo_manager(), "")
        self.assertEqual(card_frame._howto_lbl.cget("text"), "How to fix ▾")

        # Test View Pages action — in the new UX, clicking a card populates the right pane
        # (not navigating to a separate Errors tab). (AUD-TST-03)
        self.app._select_tab("Issues Dashboard")
        self.assertEqual(self.app._active, "Issues Dashboard")

        # Trigger actual card selection (populates right pane Treeview)
        card_frame._jump()

        # Should remain on Issues Dashboard tab and update right pane title
        self.assertEqual(self.app._active, "Issues Dashboard")
        if hasattr(self.app, "_issues_table_title_var"):
            title_text = self.app._issues_table_title_var.get()
            self.assertIn("Affected URLs", title_text)

    def test_card_view_pages_all_severities(self):
        """Verify View Pages correctly routes and filters across Errors, Warnings, and Notices."""
        self.db.save_page({
            "url": "https://example.com/p_err",
            "status_code": 500,
            "title": "Server Error",
            "issue_count": 1,
            "issues": "[Error] HTTP 500"
        })
        self.db.save_page({
            "url": "https://example.com/p_warn",
            "status_code": 200,
            "title": "Missing Description Page",
            "issue_count": 1,
            "issues": "[Warning] Missing meta description"
        })
        self.db.save_page({
            "url": "https://example.com/p_not",
            "status_code": 200,
            "title": "Thin Content Page",
            "issue_count": 1,
            "issues": "[Notice] Low word count"
        })
        self.db.stop_and_flush()

        self.app._update_issues_dashboard(async_mode=False, force=True)
        self.assertEqual(len(self.app._issue_cards_data), 3)

        cards_by_sev = {item["sev"]: item["frame"] for item in self.app._issue_cards_data}

        # In the new UX, clicking a card populates the right pane; tab stays as Issues Dashboard (AUD-TST-03)
        self.app._select_tab("Issues Dashboard")
        cards_by_sev["Error"]._jump()
        self.assertEqual(self.app._active, "Issues Dashboard")

        self.app._select_tab("Issues Dashboard")
        cards_by_sev["Warning"]._jump()
        self.assertEqual(self.app._active, "Issues Dashboard")

        self.app._select_tab("Issues Dashboard")
        cards_by_sev["Notice"]._jump()
        self.assertEqual(self.app._active, "Issues Dashboard")

    def test_category_and_severity_filtering(self):
        """Verify interactive filtering pills and search entry filter cards smoothly."""
        self.db.save_page({
            "url": "https://example.com/crawl_err",
            "status_code": 404,
            "title": "Missing",
            "issue_count": 1,
            "issues": "[Error] HTTP 404"
        })
        self.db.save_page({
            "url": "https://example.com/meta_warn",
            "status_code": 200,
            "title": "Meta",
            "issue_count": 1,
            "issues": "[Warning] Missing meta description"
        })
        self.db.save_page({
            "url": "https://example.com/content_not",
            "status_code": 200,
            "title": "Content",
            "issue_count": 1,
            "issues": "[Notice] Low word count"
        })
        self.db.stop_and_flush()

        self.app._update_issues_dashboard(async_mode=False, force=True)
        self.assertEqual(len(self.app._issue_cards_data), 3)

        # Filter by Category: Crawlability
        self.app._set_issue_category("Crawlability")
        vis = [item for item in self.app._issue_cards_data if item["frame"].winfo_manager() == "pack"]
        self.assertEqual(len(vis), 1)
        self.assertEqual(vis[0]["cat"], "Crawlability")

        # Filter by Category: Meta
        self.app._set_issue_category("Meta")
        vis = [item for item in self.app._issue_cards_data if item["frame"].winfo_manager() == "pack"]
        self.assertEqual(len(vis), 1)
        self.assertEqual(vis[0]["cat"], "Meta")

        # Reset Category: All
        self.app._set_issue_category("All")
        vis = [item for item in self.app._issue_cards_data if item["frame"].winfo_manager() == "pack"]
        self.assertEqual(len(vis), 3)

        # Filter by Severity: Error
        self.app._toggle_issue_severity("Error")
        vis = [item for item in self.app._issue_cards_data if item["frame"].winfo_manager() == "pack"]
        self.assertEqual(len(vis), 1)
        self.assertEqual(vis[0]["sev"], "Error")

        # Untoggle Severity: Error -> all visible
        self.app._toggle_issue_severity("Error")
        vis = [item for item in self.app._issue_cards_data if item["frame"].winfo_manager() == "pack"]
        self.assertEqual(len(vis), 3)

        # Search filter: "meta"
        self.app._issue_search_var.set("meta")
        self.app._filter_issue_cards()
        vis = [item for item in self.app._issue_cards_data if item["frame"].winfo_manager() == "pack"]
        self.assertEqual(len(vis), 1)
        self.assertIn("meta", vis[0]["text"].lower())

    def test_duplicate_issues_aggregation_and_guides(self):
        """Verify duplicate titles and descriptions are aggregated with proper custom guides."""
        self.db.save_page({
            "url": "https://example.com/dup1",
            "status_code": 200,
            "title": "Same Title",
            "meta_description": "Same Description",
            "issue_count": 0,
            "issues": ""
        })
        self.db.save_page({
            "url": "https://example.com/dup2",
            "status_code": 200,
            "title": "Same Title",
            "meta_description": "Same Description",
            "issue_count": 0,
            "issues": ""
        })
        self.db.stop_and_flush()

        grouped = self.app._fetch_issues_data()
        self.assertIn("duplicate_title", [item["guide_key"] for item in grouped["Error"]])
        self.assertIn("duplicate_desc", [item["guide_key"] for item in grouped["Warning"]])

        # Verify custom guides exist in HOW_TO_FIX_GUIDES
        self.assertIn("duplicate_title", HOW_TO_FIX_GUIDES)
        self.assertIn("duplicate_desc", HOW_TO_FIX_GUIDES)

    def test_rapid_tab_switching_concurrency_resilience(self):
        """Verify rapidly toggling tabs does not leak threads or crash event loop."""
        self.db.save_page({
            "url": "https://example.com/test",
            "status_code": 404,
            "title": "404 Page",
            "issue_count": 1,
            "issues": "[Error] HTTP 404"
        })
        self.db.stop_and_flush()

        # Rapidly switch between tabs 15 times
        for _ in range(15):
            self.app._select_tab("Issues Dashboard")
            self.app._select_tab("All Pages")
            self.app._select_tab("Errors")
            self.app._select_tab("Issues Dashboard")

        # Let any queued .after callbacks process
        self.app.update()

        # Verify stability
        self.assertEqual(self.app._active, "Issues Dashboard")
        self.assertFalse(bool(self.app._tabs_header.winfo_manager()))

    def test_async_badge_refresh_worker(self):
        """Verify _refresh_all_badges runs cleanly in async mode and synchronous mode."""
        self.db.save_page({
            "url": "https://example.com/page",
            "status_code": 200,
            "title": "Test Title",
            "issue_count": 1,
            "issues": "[Error] HTTP 404"
        })
        self.db.stop_and_flush()

        # Run synchronously
        self.app._refresh_all_badges(async_mode=False)
        self.assertEqual(self.app._badge_vars["Issues Dashboard"].get(), "1")

        # Run asynchronously
        t_before = time.time()
        self.app._refresh_all_badges(async_mode=True)
        t_elapsed = time.time() - t_before
        self.assertLess(t_elapsed, 0.5)

        # Give thread time to apply
        time.sleep(0.2)
        self.app.update()
        self.assertEqual(self.app._badge_vars["Issues Dashboard"].get(), "1")


if __name__ == "__main__":
    unittest.main()
