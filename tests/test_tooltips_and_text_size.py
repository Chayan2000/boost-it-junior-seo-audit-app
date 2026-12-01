"""
tests/test_tooltips_and_text_size.py
  - Tooltip / HeadingTooltip open, close and clean up
  - every sidebar view, stat card and table heading has help text (or is on the skip list)
  - every font size goes through fonts.fs() / fonts.cfs(); CTk widgets use cfs()
  - the Site Score tooltip explains the current score
"""

import os
import re
import sys
import tkinter as tk
import unittest
from tkinter import ttk

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from boost_it.ui.components.tooltip import Tooltip, HeadingTooltip
from boost_it.ui.fonts import fs, cfs, TEXT_MIN, SMALL_MIN
from boost_it.ui.help_text import (TOOLBAR_HELP, STAT_HELP, NAV_HELP, COLUMN_HELP,
                                   COLUMN_HELP_SKIP)


def _tip_windows(root):
    found, stack = [], [root]
    while stack:
        w = stack.pop()
        for c in w.winfo_children():
            if isinstance(c, tk.Toplevel):
                found.append(c)
            stack.append(c)
    return found


class TestTooltipWidget(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("400x200+0+0")
        self.btn = tk.Label(self.root, text="hover me")
        self.btn.pack()
        self.root.update()

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def test_show_and_hide(self):
        tip = Tooltip(self.btn, "Helpful text")
        tip.show()
        self.assertTrue(tip.visible)
        self.assertEqual(len(_tip_windows(self.root)), 1)
        tip.hide()
        self.assertFalse(tip.visible)
        self.assertEqual(_tip_windows(self.root), [])

    def test_dynamic_text_and_empty_text(self):
        state = {"text": ""}
        tip = Tooltip(self.btn, lambda: state["text"])
        tip.show()
        self.assertFalse(tip.visible, "empty text must not open a tip")
        state["text"] = "Now there is something to say"
        tip.show()
        self.assertTrue(tip.visible)
        tip.hide()

    def test_click_hides(self):
        tip = Tooltip(self.btn, "x")
        tip.show()
        tip._on_press()
        self.assertFalse(tip.visible)

    def test_existing_bindings_are_kept(self):
        hits = []
        self.btn.bind("<Enter>", lambda e: hits.append("own"))
        Tooltip(self.btn, "x")
        self.btn.event_generate("<Enter>")
        self.root.update()
        self.assertEqual(hits, ["own"])

    def test_destroying_the_widget_closes_the_tip(self):
        tip = Tooltip(self.btn, "x")
        tip.show()
        self.btn.destroy()
        self.root.update()
        self.assertEqual(_tip_windows(self.root), [])

    def test_pending_tip_is_cancelled_on_leave(self):
        tip = Tooltip(self.btn, "x", delay=50)
        tip._on_enter()
        self.assertIsNotNone(tip._after_id)
        tip.hide()
        self.assertIsNone(tip._after_id)

    def test_heading_tooltip_text(self):
        tree = ttk.Treeview(self.root, columns=("a", "b"), show="headings")
        tree.heading("a", text="Inlinks")
        tree.heading("b", text="URL")
        tree.pack()
        ht = HeadingTooltip(tree, COLUMN_HELP)
        self.assertIn("internal links", ht.text_for_column("#1"))
        self.assertEqual(ht.text_for_column("#2"), "")


class TestHelpCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import boost_it.ui.views.main_window as mw
        cls.mw = mw
        cls.app = mw.App()
        cls.app.withdraw()
        cls.app.update_idletasks()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.app.destroy()
        except Exception:
            pass

    def test_every_view_has_help(self):
        missing = [v for v in self.app._frames if not NAV_HELP.get(v)]
        self.assertEqual(missing, [])

    def test_every_stat_card_has_help(self):
        missing = [k for k in self.app._stat_vars if not STAT_HELP.get(k)]
        self.assertEqual(missing, [])

    def test_every_table_heading_has_help_or_is_skipped(self):
        headings, stack = set(), [self.app]
        while stack:
            w = stack.pop()
            if isinstance(w, ttk.Treeview):
                headings.update(str(w.heading(c, "text")).strip() for c in w["columns"])
            stack.extend(w.winfo_children())
        headings.discard("")
        undecided = sorted(h for h in headings if h not in COLUMN_HELP and h not in COLUMN_HELP_SKIP)
        self.assertEqual(undecided, [], "add help text or list the heading in COLUMN_HELP_SKIP")

    def test_heading_tooltips_survive_the_tables_own_motion_binding(self):
        # _build_tree_frame binds <Motion> without add="+", which replaces earlier
        # bindings; the heading tooltip must be attached after it, so both remain.
        trees, stack = [], [self.app]
        while stack:
            w = stack.pop()
            if isinstance(w, ttk.Treeview):
                trees.append(w)
            stack.extend(w.winfo_children())
        self.assertTrue(trees)
        for tree in trees:
            script = tree.bind("<Motion>")
            handlers = [line for line in script.splitlines() if line.strip()]
            own_hover = tree.cget("style") == "T.Treeview" and tree in self.app._trees.values()
            self.assertGreaterEqual(len(handlers), 2 if own_hover else 1, str(tree))
            self.assertIn("_on_motion", script)

    def test_toolbar_help_entries_are_non_empty(self):
        self.assertTrue(all(TOOLBAR_HELP.values()))

    def test_score_tooltip(self):
        self.app._health_score_var.set("")
        self.assertEqual(self.app._score_tooltip_text(), "")
        self.app._health_score_var.set("  Site Score: 62/100  Needs Work  ")
        self.app._health_breakdown = ["On-page warnings (40% of pages)"]
        text = self.app._score_tooltip_text()
        self.assertIn("45%", text)
        self.assertIn("On-page warnings (40% of pages)", text)
        self.app._health_score_var.set("  Site unreachable  ")
        self.assertIn("no score", self.app._score_tooltip_text())


class TestTextSize(unittest.TestCase):
    SOURCES = ["boost_it/ui/views/main_window.py", "boost_it/ui/components/settings_dialog.py"]

    def test_floors(self):
        self.assertEqual(fs(8), TEXT_MIN)
        self.assertEqual(fs(9), TEXT_MIN)
        self.assertEqual(fs(8, small=True), SMALL_MIN)
        self.assertEqual(fs(13), 13)
        self.assertGreaterEqual(TEXT_MIN, 10)

    def test_ctk_size_is_points_in_pixels(self):
        self.assertEqual(cfs(12), 16)
        self.assertEqual(cfs(9), round(TEXT_MIN * 96 / 72))

    def test_no_hard_coded_font_sizes(self):
        pattern = re.compile(r'\("(Segoe UI|Cascadia Mono|Consolas)",\s*\d')
        for rel in self.SOURCES:
            src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            self.assertEqual(pattern.findall(src), [], f"{rel}: route font sizes through fs()/cfs()")

    def test_ctk_widgets_use_cfs(self):
        call = re.compile(r'ctk\.CTk\w+\(')
        for rel in self.SOURCES:
            src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            for m in call.finditer(src):
                depth, j = 1, m.end()
                while depth and j < len(src):
                    depth += {"(": 1, ")": -1}.get(src[j], 0)
                    j += 1
                span = src[m.end():j]
                bad = re.findall(r'(?<![c\w])fs\(', span)
                self.assertEqual(bad, [], f"{rel}:{src[:m.start()].count(chr(10)) + 1} "
                                          f"CTk widgets read sizes as pixels: use cfs()")


if __name__ == "__main__":
    unittest.main()
