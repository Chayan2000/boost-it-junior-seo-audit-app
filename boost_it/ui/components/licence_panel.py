"""Licence UI: a panel for Settings > Licence and the start-up gate window."""
import tkinter as tk
import customtkinter as ctk

from boost_it.licensing import LICENSED, LicenceManager
from boost_it.ui.fonts import fs, cfs

C = {
    "bg": "#09090B", "card2": "#27272A", "border": "#27272A", "text": "#FAFAFA",
    "muted": "#A1A1AA", "brand": "#EAB308", "brand2": "#CA8A04",
    "danger": "#EF4444", "success": "#22C55E", "input": "#18181B",
}


class LicencePanel(tk.Frame):
    """Status line, key box and Activate button. on_change(status) runs after activation."""

    def __init__(self, parent, manager: LicenceManager = None, on_change=None):
        super().__init__(parent, bg=C["bg"])
        self.manager = manager or LicenceManager()
        self.on_change = on_change

        self.status_var = tk.StringVar()
        self.status_lbl = tk.Label(self, textvariable=self.status_var, font=("Segoe UI", fs(10), "bold"),
                                   bg=C["bg"], fg=C["text"], anchor="w", justify="left", wraplength=480)
        self.status_lbl.pack(anchor="w", fill="x", pady=(8, 10))

        tk.Label(self, text="Licence key", font=("Segoe UI", fs(10)), bg=C["bg"], fg=C["text"],
                 anchor="w").pack(anchor="w", pady=(4, 2))
        self.key_box = ctk.CTkTextbox(self, height=70, font=("Cascadia Mono", cfs(9)),
                                      fg_color=C["input"], text_color=C["text"],
                                      border_color=C["border"], border_width=1, wrap="char")
        self.key_box.pack(fill="x")

        row = tk.Frame(self, bg=C["bg"])
        row.pack(fill="x", pady=(8, 0))
        ctk.CTkButton(row, text="Activate", font=("Segoe UI", cfs(10), "bold"),
                      fg_color=C["brand"], text_color="#111114", hover_color=C["brand2"],
                      width=110, command=self._activate).pack(side="left")
        self.msg_var = tk.StringVar()
        self.msg_lbl = tk.Label(row, textvariable=self.msg_var, font=("Segoe UI", fs(9)),
                                bg=C["bg"], fg=C["muted"], anchor="w", justify="left", wraplength=360)
        self.msg_lbl.pack(side="left", padx=10, fill="x", expand=True)
        self.refresh()

    def refresh(self):
        st = self.manager.status()
        self.status_var.set(st.describe())
        self.status_lbl.configure(fg=C["success"] if st.state == LICENSED
                                  else (C["text"] if st.can_use_app else C["danger"]))
        return st

    def _activate(self):
        ok, msg = self.manager.activate(self.key_box.get("1.0", "end"))
        self.msg_var.set(msg)
        self.msg_lbl.configure(fg=C["success"] if ok else C["danger"])
        st = self.refresh()
        if ok:
            self.key_box.delete("1.0", "end")
            if self.on_change:
                self.on_change(st)


def run_licence_gate(manager: LicenceManager = None) -> bool:
    """Show a blocking window when the trial or licence has ended.

    Returns True if the app may start (already allowed, or a key was activated).
    """
    manager = manager or LicenceManager()
    if manager.status().can_use_app:
        return True

    result = {"ok": False}
    win = ctk.CTk()
    win.title("Boost It Junior  -  Licence")
    win.configure(fg_color=C["bg"])
    win.resizable(False, False)

    frame = tk.Frame(win, bg=C["bg"])
    frame.pack(fill="both", expand=True, padx=20, pady=18)
    tk.Label(frame, text="Activate Boost It Junior", font=("Segoe UI", fs(13), "bold"),
             bg=C["bg"], fg=C["text"], anchor="w").pack(anchor="w")

    def _done(_st):
        result["ok"] = True
        win.after(900, win.destroy)

    LicencePanel(frame, manager, on_change=_done).pack(fill="x")
    ctk.CTkButton(frame, text="Quit", font=("Segoe UI", cfs(10)), fg_color=C["card2"],
                  text_color=C["text"], hover_color=C["border"], width=90,
                  command=win.destroy).pack(anchor="e", pady=(14, 0))

    win.update_idletasks()
    w, h = max(560, win.winfo_reqwidth()), win.winfo_reqheight()
    x = (win.winfo_screenwidth() - w) // 2
    y = (win.winfo_screenheight() - h) // 2
    win.geometry(f"{w}x{h}+{x}+{y}")
    win.mainloop()
    return result["ok"]
