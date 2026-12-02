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


_CURRENT = [None]   # the one _TipWindow on screen; opening another closes it


class _TipWindow:
    """The floating window itself, shared by Tooltip and HeadingTooltip."""

    def __init__(self, owner):
        self.owner = owner
        self.win = None

    def show(self, text, x, y):
        self.hide()
        if not text:
            return
        if _CURRENT[0] is not None and _CURRENT[0] is not self:
            _CURRENT[0].hide()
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
        _CURRENT[0] = self

    def hide(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None
        if _CURRENT[0] is self:
            _CURRENT[0] = None

    @property
    def visible(self):
        return self.win is not None


class Tooltip:
    """Hover tip for a widget or a group of widgets.

    Whether the pointer is "over" the tip's widgets is decided by geometry, and
    while a tip is pending or shown a watchdog re-checks that every WATCH_MS.
    Relying on <Leave> alone left tips stuck open on Windows: CustomTkinter
    widgets are a frame holding a canvas and an inner tk.Entry/Label, and
    CTk's own bind() only reaches the inner part, so leaving across the outer
    border never delivered a <Leave> to us.
    """

    WATCH_MS = 120

    def __init__(self, widgets, text, delay=SHOW_DELAY_MS):
        self.widgets = widgets if isinstance(widgets, (list, tuple)) else [widgets]
        self.anchor = self.widgets[0]
        self.text = text
        self.delay = delay
        self._after_id = None
        self._watch_id = None
        self._tip = _TipWindow(self.anchor)
        for w in self.widgets:
            self._bind_all_levels(w)
        try:
            tk.Misc.bind(self.anchor, "<Destroy>", self._on_destroy, "+")
        except tk.TclError:
            pass

    def _bind_all_levels(self, widget):
        """Bind on the widget itself (bypassing CTk's bind) and on every child."""
        for seq, func in (("<Enter>", self._on_enter), ("<Leave>", self._on_leave),
                          ("<ButtonPress>", self._on_press), ("<Unmap>", self._on_press)):
            try:
                tk.Misc.bind(widget, seq, func, "+")
            except tk.TclError:
                pass
        try:
            children = widget.winfo_children()
        except tk.TclError:
            children = []
        for child in children:
            self._bind_all_levels(child)

    def current_text(self):
        try:
            return self.text() if callable(self.text) else self.text
        except Exception:
            return ""

    def pointer_inside(self):
        """True while the pointer is inside any of the group's widgets (by geometry)."""
        try:
            px, py = self.anchor.winfo_pointerxy()
        except (tk.TclError, KeyError):
            return False
        for w in self.widgets:
            try:
                if not w.winfo_viewable():
                    continue
                x, y = w.winfo_rootx(), w.winfo_rooty()
                if x <= px < x + w.winfo_width() and y <= py < y + w.winfo_height():
                    return True
            except tk.TclError:
                continue
        return False

    # events
    def _on_enter(self, _event=None):
        if self._tip.visible or self._after_id is not None:
            return
        try:
            self._after_id = self.anchor.after(self.delay, self._show_if_hovered)
        except tk.TclError:
            return
        self._start_watch()

    def _on_leave(self, _event=None):
        # Moving between parts of the same widget (or group) fires <Leave> too.
        if not self.pointer_inside():
            self.hide()

    def _on_press(self, _event=None):
        self.hide()

    def _on_destroy(self, event=None):
        if event is None or event.widget is self.anchor:
            self.hide()

    def _start_watch(self):
        if self._watch_id is None:
            try:
                self._watch_id = self.anchor.after(self.WATCH_MS, self._watch)
            except tk.TclError:
                self._watch_id = None

    def _watch(self):
        """Close the tip (or cancel a pending one) as soon as the pointer is elsewhere."""
        self._watch_id = None
        if not (self._tip.visible or self._after_id is not None):
            return
        if not self.pointer_inside():
            self.hide()
            return
        self._start_watch()

    def _show_if_hovered(self):
        self._after_id = None
        if self.pointer_inside():
            self.show()
        else:
            self.hide()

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
        if self._tip.visible:
            self._start_watch()

    def hide(self):
        self._cancel()
        if self._watch_id is not None:
            try:
                self.anchor.after_cancel(self._watch_id)
            except tk.TclError:
                pass
            self._watch_id = None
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
