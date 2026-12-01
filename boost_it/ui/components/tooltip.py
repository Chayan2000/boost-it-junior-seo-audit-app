"""Hover tooltips for Tk / CustomTkinter widgets.

    Tooltip(widget, "Static text")
    Tooltip(widget, lambda: "Text worked out when the tip opens")   # "" -> no tip
    Tooltip([outer, label, icon], "One tip for a group of widgets")
    HeadingTooltip(tree, {"Inlinks": "…", ...})                     # Treeview column headings

Bindings use add="+", so existing <Enter>/<Leave> handlers (hover colours) keep
working. A group of widgets shares one tip: moving between the children of a card
does not close and reopen it.
"""

import tkinter as tk

TIP_BG = "#27272A"
TIP_FG = "#F4F4F5"
TIP_BORDER = "#52525B"
TIP_FONT = ("Segoe UI", 10)
SHOW_DELAY_MS = 450
WRAP_PX = 340


class _TipWindow:
    """The floating window itself, shared by Tooltip and HeadingTooltip."""

    def __init__(self, owner):
        self.owner = owner
        self.win = None

    def show(self, text, x, y):
        self.hide()
        if not text:
            return
        try:
            win = tk.Toplevel(self.owner)
        except tk.TclError:
            return
        win.wm_overrideredirect(True)
        try:
            win.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        frame = tk.Frame(win, bg=TIP_BG, highlightthickness=1, highlightbackground=TIP_BORDER)
        frame.pack()
        tk.Label(frame, text=text, font=TIP_FONT, bg=TIP_BG, fg=TIP_FG, justify="left",
                 wraplength=WRAP_PX, padx=10, pady=6).pack()
        win.update_idletasks()
        # Keep the tip on screen: flip left of the right edge, above the bottom edge.
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        # Keep it inside the app window when we can (wide or multi-monitor setups),
        # otherwise inside the screen.
        right = sw
        try:
            top = self.owner.winfo_toplevel()
            if top.winfo_width() > 1:
                right = min(sw, top.winfo_rootx() + top.winfo_width())
        except tk.TclError:
            pass
        x = max(4, min(x, right - w - 4))
        if y + h > sh - 4:
            y = max(4, y - h - 40)
        win.wm_geometry(f"+{int(x)}+{int(y)}")
        self.win = win

    def hide(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None

    @property
    def visible(self):
        return self.win is not None


class Tooltip:
    def __init__(self, widgets, text, delay=SHOW_DELAY_MS):
        self.widgets = widgets if isinstance(widgets, (list, tuple)) else [widgets]
        self.anchor = self.widgets[0]
        self.text = text
        self.delay = delay
        self._after_id = None
        self._tip = _TipWindow(self.anchor)
        for w in self.widgets:
            self._bind(w, "<Enter>", self._on_enter)
            self._bind(w, "<Leave>", self._on_leave)
            self._bind(w, "<ButtonPress>", self._on_press)
            self._bind(w, "<Unmap>", self._on_press)
        self._bind(self.anchor, "<Destroy>", self._on_destroy)

    @staticmethod
    def _bind(widget, seq, func):
        try:
            widget.bind(seq, func, add="+")
        except (TypeError, ValueError):   # CTk widgets take add=True
            widget.bind(seq, func, add=True)

    def current_text(self):
        try:
            return self.text() if callable(self.text) else self.text
        except Exception:
            return ""

    # events
    def _on_enter(self, _event=None):
        self._cancel()
        if not self._tip.visible:
            try:
                self._after_id = self.anchor.after(self.delay, self.show)
            except tk.TclError:
                pass

    def _on_leave(self, event=None):
        # Leaving one child of the group for another is not leaving the group.
        try:
            px, py = self.anchor.winfo_pointerxy()
            under = self.anchor.winfo_containing(px, py)
        except (tk.TclError, KeyError):
            under = None
        if under is not None and any(self._is_inside(under, w) for w in self.widgets):
            return
        self.hide()

    def _on_press(self, _event=None):
        self.hide()

    def _on_destroy(self, event=None):
        if event is None or event.widget is self.anchor:
            self.hide()

    @staticmethod
    def _is_inside(widget, container):
        while widget is not None:
            if widget is container:
                return True
            widget = getattr(widget, "master", None)
        return False

    # public
    def show(self):
        self._after_id = None
        try:
            if not self.anchor.winfo_viewable():
                return
            x = self.anchor.winfo_rootx()
            y = self.anchor.winfo_rooty() + self.anchor.winfo_height() + 6   # below, never under the pointer
        except tk.TclError:
            return
        self._tip.show(self.current_text(), x, y)

    def hide(self):
        self._cancel()
        self._tip.hide()

    def _cancel(self):
        if self._after_id is not None:
            try:
                self.anchor.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    @property
    def visible(self):
        return self._tip.visible


class HeadingTooltip:
    """Tooltips for ttk.Treeview column headings, keyed by heading text."""

    def __init__(self, tree, help_by_heading, delay=SHOW_DELAY_MS):
        self.tree = tree
        self.help = help_by_heading
        self.delay = delay
        self._col = None
        self._after_id = None
        self._tip = _TipWindow(tree)
        tree.bind("<Motion>", self._on_motion, add="+")
        tree.bind("<Leave>", lambda e: self.hide(), add="+")
        tree.bind("<ButtonPress>", lambda e: self.hide(), add="+")
        tree.bind("<Destroy>", lambda e: self.hide() if e.widget is tree else None, add="+")

    def text_for_column(self, col_id):
        try:
            heading = self.tree.heading(col_id, "text")
        except tk.TclError:
            return ""
        return self.help.get(str(heading).strip(), "")

    def _on_motion(self, event):
        try:
            region = self.tree.identify_region(event.x, event.y)
            # The thin divider between headings counts as the heading too.
            col = self.tree.identify_column(event.x) if region in ("heading", "separator") else None
        except tk.TclError:
            col = None
        if col == self._col:
            return
        self.hide()
        self._col = col
        if col and self.text_for_column(col):
            x, y = event.x_root, self.tree.winfo_rooty() + 32
            self._after_id = self.tree.after(self.delay, lambda: self._tip.show(self.text_for_column(col), x, y))

    def hide(self):
        if self._after_id is not None:
            try:
                self.tree.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._tip.hide()
        self._col = None
