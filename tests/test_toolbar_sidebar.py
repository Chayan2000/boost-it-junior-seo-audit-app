"""
tests/test_toolbar_sidebar.py
Simplified toolbar and sidebar:
  - one state method decides which actions are available (idle / crawling / audit / cleared)
  - Start + Quick Scan and Pause + Stop swap inside one fixed slot
  - Saved Crawls / Save / Clear live in the "Audits" menu; the five report buttons
    live in the "Export & Share" menu
  - sidebar sections collapse, remember their state, and open when one of their
    views is selected
  - a Quick Scan that never starts restores the user's Pages / Depth limits
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import boost_it.ui.views.main_window as mw
from main import App


class _Base(unittest.TestCase):
    remembered_sections = []

    def setUp(self):
        self.saved = []
        settings = {"sidebar_open_sections": list(self.remembered_sections)}
        self._patches = [
            mock.patch.object(mw, "load_settings", lambda: dict(settings)),
            mock.patch.object(mw, "save_settings", lambda data: self.saved.append(dict(data))),
            mock.patch.object(mw.messagebox, "showerror", lambda *a, **k: None),
            mock.patch.object(mw.messagebox, "askyesno", lambda *a, **k: True),
        ]
        for p in self._patches:
            p.start()
        self.app = App()
        self.app.withdraw()
        self.app.update_idletasks()

    def tearDown(self):
        try:
            self.app.destroy()
        except Exception:
            pass
        for p in reversed(self._patches):
            p.stop()

    # helpers
    def audit_states(self):
        m, idx = self.app._audit_menu, self.app._audit_menu_idx
        return {k: m.entrycget(i, "state") for k, i in idx.items()}

    def export_states(self):
        m = self.app._export_menu
        return [m.entrycget(i, "state") for i in range(m.index("end") + 1) if m.type(i) != "separator"]

    def slot(self):
        return ("running" if self.app._running_controls.winfo_manager() else "") + \
               ("idle" if self.app._idle_controls.winfo_manager() else "")


class TestActionStates(_Base):
    def test_idle_without_audit(self):
        self.assertEqual(self.slot(), "idle")
        self.assertEqual(self.audit_states(), {"load": "normal", "save": "disabled", "clear": "disabled"})
        self.assertEqual(set(self.export_states()), {"disabled"})
        self.assertEqual(str(self.app._export_menu_btn.cget("state")), "disabled")

    def test_crawling_swaps_controls_and_locks_menus(self):
        self.app._is_crawl = True
        self.app._update_action_states()
        self.assertEqual(self.slot(), "running")
        self.assertEqual(set(self.audit_states().values()), {"disabled"})
        self.assertEqual(set(self.export_states()), {"disabled"})
        self.assertEqual(str(self.app._audit_menu_btn.cget("state")), "disabled")

    def test_finished_audit_enables_everything(self):
        self.app._is_crawl = False
        self.app._has_audit = True
        self.app._update_action_states()
        self.assertEqual(self.slot(), "idle")
        self.assertEqual(set(self.audit_states().values()), {"normal"})
        self.assertEqual(set(self.export_states()), {"normal"})
        self.assertEqual(len(self.export_states()), 5)

    def test_clear_disables_audit_actions_again(self):
        self.app._has_audit = True
        self.app._update_action_states()
        self.app._clear_audit()
        self.assertEqual(self.audit_states(), {"load": "normal", "save": "disabled", "clear": "disabled"})
        self.assertEqual(set(self.export_states()), {"disabled"})

    def test_clear_menu_entry_asks_then_clears(self):
        self.app._has_audit = True
        self.app._update_action_states()
        with mock.patch.object(self.app, "_clear_audit") as clear:
            self.app._audit_menu.invoke(self.app._audit_menu_idx["clear"])
            clear.assert_called_once()

    def test_clear_menu_entry_respects_no(self):
        self.app._has_audit = True
        self.app._update_action_states()
        with mock.patch.object(mw.messagebox, "askyesno", lambda *a, **k: False), \
             mock.patch.object(self.app, "_clear_audit") as clear:
            self.app._audit_menu.invoke(self.app._audit_menu_idx["clear"])
            clear.assert_not_called()

    def test_slot_keeps_its_place_in_the_toolbar(self):
        before = self.app._audit_menu_btn.master.pack_slaves()
        self.app._is_crawl = True
        self.app._update_action_states()
        self.app._is_crawl = False
        self.app._update_action_states()
        self.assertEqual(self.app._audit_menu_btn.master.pack_slaves(), before)

    def test_missing_start_button_state_method_now_exists(self):
        self.assertTrue(callable(getattr(self.app, "_update_start_button_state", None)))


class TestQuickScanAbort(_Base):
    def test_invalid_address_restores_limits(self):
        self.app.max_pages_var.set("300")
        self.app.max_depth_var.set("7")
        self.app.url_var.set("")
        self.app._quick_scan()
        self.assertEqual(self.app.max_pages_var.get(), "300")
        self.assertEqual(self.app.max_depth_var.get(), "7")
        self.assertFalse(self.app._is_quick_scan)
        self.assertFalse(self.app._is_crawl)


class TestSidebarSections(_Base):
    def is_open(self, name):
        return bool(self.app._nav_sections[name]["body"].winfo_manager())

    def test_only_overview_open_by_default(self):
        self.assertTrue(self.is_open("Overview"))
        for name in ("Content Audit", "Technical SEO", "Agency Tools"):
            self.assertFalse(self.is_open(name), name)

    def test_selecting_a_hidden_view_opens_its_section(self):
        self.app._select_tab("Server Logs")
        self.assertTrue(self.is_open("Technical SEO"))
        self.app._select_tab("Meta")
        self.assertTrue(self.is_open("Content Audit"))

    def test_toggle_keeps_header_above_items_and_is_remembered(self):
        self.app._toggle_section("Content Audit")
        self.assertTrue(self.is_open("Content Audit"))
        body = self.app._nav_sections["Content Audit"]["body"]
        header, packed_body = body.master.pack_slaves()
        self.assertIs(packed_body, body)
        self.assertIn("Content Audit", self.saved[-1]["sidebar_open_sections"])
        self.app._toggle_section("Content Audit")
        self.assertFalse(self.is_open("Content Audit"))
        self.assertNotIn("Content Audit", self.saved[-1]["sidebar_open_sections"])

    def test_overview_is_not_collapsible(self):
        self.app._toggle_section("Overview")
        self.assertTrue(self.is_open("Overview"))

    def test_every_view_still_has_a_sidebar_entry(self):
        for label in self.app._frames:
            self.assertIn(label, self.app._sidebar_btns)


class TestRememberedSections(_Base):
    remembered_sections = ["Technical SEO"]

    def test_remembered_section_opens_on_launch(self):
        self.assertTrue(self.app._nav_sections["Technical SEO"]["body"].winfo_manager())
        self.assertFalse(self.app._nav_sections["Content Audit"]["body"].winfo_manager())


if __name__ == "__main__":
    unittest.main()
