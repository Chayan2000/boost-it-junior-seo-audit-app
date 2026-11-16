# write_main.py
with open("main_rewrite.py", "w", encoding="utf-8") as f:
    f.write('''# main.py - Boost It Local v2: Windows SEO Audit Tool (Improved UI/UX)
import sys, os, threading, queue, sqlite3, tkinter as tk
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk

from crawler import crawl, stop_crawl
from exporter import export_to_csv
from database import SqliteStorageEngine

# ─── Theme ────────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

# ─── Palette ──────────────────────────────────────────────────────────────────
C = {
    "brand":    "#5B4EE9",
    "brand2":   "#4338CA",
    "success":  "#059669",
    "danger":   "#DC2626",
    "warning":  "#D97706",
    "bg":       "#F0F4F8",
    "sidebar":  "#1E2434",
    "sidebar2": "#252D40",
    "card":     "#FFFFFF",
    "border":   "#E2E8F0",
    "text":     "#1E293B",
    "muted":    "#64748B",
    "row_alt":  "#F8FAFC",
    "row_err":  "#FEF2F2",
    "row_warn": "#FFFBEB",
    "row_info": "#EFF6FF",
    "row_sel":  "#EDE9FE",
}

# ─── Column definitions ───────────────────────────────────────────────────────
TAB_COLUMNS = {
    "All Pages": [
        ("URL",        "url",                    340, "w"),
        ("Status",     "status_code",             68, "center"),
        ("Title",      "title",                  200, "w"),
        ("Title Len",  "title_length",            78, "center"),
        ("Desc Len",   "meta_description_length", 78, "center"),
        ("H1",         "h1_count",                48, "center"),
        ("Words",      "word_count",              66, "center"),
        ("Issues",     "issue_count",             62, "center"),
    ],
    "Issues Only": [
        ("URL",        "url",         360, "w"),
        ("Status",     "status_code",  68, "center"),
        ("# Issues",   "issue_count",  76, "center"),
        ("Details",    "issues",      540, "w"),
    ],
    "Meta": [
        ("URL",         "url",                    300, "w"),
        ("Title",       "title",                  190, "w"),
        ("Title Len",   "title_length",            78, "center"),
        ("Title Issue", "title_issue",            130, "w"),
        ("Desc Len",    "meta_description_length", 78, "center"),
        ("Desc Issue",  "meta_description_issue", 140, "w"),
        ("OG Title",    "og_title",               160, "w"),
    ],
    "Headings": [
        ("URL",       "url",           300, "w"),
        ("H1 Count",  "h1_count",       76, "center"),
        ("H1 Text",   "h1_text",       230, "w"),
        ("H2 Count",  "h2_count",       76, "center"),
        ("H3 Count",  "h3_count",       76, "center"),
        ("Issue",     "heading_issue", 170, "w"),
    ],
    "Images": [
        ("Source URL",   "url",                 330, "w"),
        ("Image URL",    "image_url",           330, "w"),
        ("Alt Text",     "alt_text",            150, "w"),
        ("Size",         "size_bytes",           80, "center"),
        ("Issue",        "issue",               170, "w"),
    ],
    "Links": [
        ("URL",         "url",            310, "w"),
        ("Status",      "status_code",     68, "center"),
        ("Redirect To", "redirect_url",   270, "w"),
    ],
    "Internal Links": [
        ("Source URL",  "source_url",      310, "w"),
        ("Target URL",  "target_url",      310, "w"),
        ("Anchor Text", "anchor_text",     150, "w"),
        ("Rel",         "rel",              80, "center"),
    ],
    "Technical": [
        ("URL",          "url",          270, "w"),
        ("Canonical",    "canonical",    200, "w"),
        ("Meta Robots",  "meta_robots",  104, "center"),
        ("Indexable",    "is_indexable",  84, "center"),
        ("Lang",         "lang",          60, "center"),
        ("Schema",       "has_schema",    72, "center"),
        ("Schema Types", "schema_types", 180, "w"),
    ],
}

SIDEBAR_ITEMS = [
    ("🌐", "All Pages"),
    ("⚠️",  "Issues Only"),
    ("🏷️",  "Meta"),
    ("📝", "Headings"),
    ("🖼️",  "Images"),
    ("🔗", "Links"),
    ("🔗", "Internal Links"),
    ("⚙️",  "Technical"),
]

def _row_tag(row_dict):
    c = row_dict.get("status_code", 0) or 0
    n = row_dict.get("issue_count", 0) or 0
    if c >= 400 or c == 0: return "err"
    if n >= 3:              return "warn"
    if n > 0:               return "info"
    return "ok"

def _fmt(val):
    if isinstance(val, bool): return "Yes" if val else "No"
    return str(val) if val is not None else ""

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Boost It Local  —  SEO Audit Tool")
        self.geometry("1380x820")
        self.minsize(1000, 620)
        self.configure(fg_color=C["bg"])

        try:
            _img = tk.PhotoImage(file=os.path.join(os.path.dirname(__file__), "icons", "icon128.png"))
            self.iconphoto(True, _img)
        except Exception:
            pass

        self.db_engine = None
        self.ui_queue = queue.Queue()
        self._is_crawl = False
        self._sort_rev = False
        self._sort_col = "url"
        self._active   = "All Pages"
        
        self.stat_pages = 0
        self.stat_issues = 0
        self.stat_broken = 0
        self.stat_no_title = 0
        self.stat_no_desc = 0
        self.stat_no_alt = 0
        
        self.badge_counts = {k: 0 for k in [i[1] for i in SIDEBAR_ITEMS]}

        self._apply_style()
        self._build()
        self._schedule_ui_tick()

    def _apply_style(self):
        s = ttk.Style()
        s.theme_use("default")
        s.configure("T.Treeview",
            font=("Segoe UI", 10), rowheight=28,
            fieldbackground=C["card"], background=C["card"],
            foreground=C["text"], borderwidth=0, relief="flat")
        s.configure("T.Treeview.Heading",
            font=("Segoe UI", 10, "bold"),
            background="#EEF2FF", foreground=C["brand"],
            relief="flat", borderwidth=0, padding=(8, 7))
        s.map("T.Treeview",
            background=[("selected", C["row_sel"])],
            foreground=[("selected", C["brand"])])
        s.map("T.Treeview.Heading",
            background=[("active", "#DDD6FE")])
        s.configure("TProgressbar",
            troughcolor="#E2E8F0", background=C["brand"],
            thickness=8, borderwidth=0)

    def _build(self):
        # ── TOP BAR ───────────────────────────────────────────────────────────
        topbar = tk.Frame(self, bg=C["sidebar"], height=56)
        topbar.pack(fill="x", side="top")
        topbar.pack_propagate(False)
        logo_f = tk.Frame(topbar, bg=C["sidebar"])
        logo_f.pack(side="left", padx=(18, 0))
        try:
            from PIL import Image
            logo_path = os.path.join(os.path.dirname(__file__), "icons", "logo.png")
            self._logo_img = ctk.CTkImage(Image.open(logo_path), size=(32, 32))
            ctk.CTkLabel(logo_f, text="", image=self._logo_img, fg_color=C["sidebar"], bg_color=C["sidebar"]).pack(side="left")
        except Exception:
            tk.Label(logo_f, text="⚡", font=("Segoe UI", 22),
                     bg=C["sidebar"], fg=C["brand"]).pack(side="left")

        tk.Label(logo_f, text="Boost It Local", font=("Segoe UI", 15, "bold"),
                 bg=C["sidebar"], fg="#FFFFFF").pack(side="left", padx=(6, 0))
        tk.Label(logo_f, text="SEO Audit Tool", font=("Segoe UI", 9),
                 bg=C["sidebar"], fg="#94A3B8").pack(side="left", padx=(8, 0), pady=(4, 0))
        tk.Label(topbar, text="v2.0", font=("Segoe UI", 8, "bold"),
                 bg="#312E81", fg="#A5B4FC", padx=7, pady=2).pack(side="right", padx=18)

        # ── BODY ──────────────────────────────────────────────────────────────
        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)

        # ── SIDEBAR ───────────────────────────────────────────────────────────
        sidebar = tk.Frame(body, bg=C["sidebar"], width=192)
        sidebar.pack(fill="y", side="left")
        sidebar.pack_propagate(False)
        tk.Frame(sidebar, bg="#334155", height=1).pack(fill="x", pady=(0, 8))
        self._sidebar_btns = {}
        self._badge_vars   = {}
        for icon, label in SIDEBAR_ITEMS:
            self._make_sidebar_btn(sidebar, icon, label)
        tk.Frame(sidebar, bg="#334155", height=1).pack(fill="x", side="bottom", pady=(8, 0))
        self._export_btn_sidebar = tk.Button(
            sidebar, text="⬇  Export CSV",
            font=("Segoe UI", 10, "bold"),
            bg="#312E81", fg="#A5B4FC",
            activebackground="#4338CA", activeforeground="#FFFFFF",
            relief="flat", bd=0, padx=14, pady=9, cursor="hand2",
            command=self._export_csv)
        self._export_btn_sidebar.pack(fill="x", side="bottom", padx=10, pady=(0, 12))

        # ── MAIN CONTENT ──────────────────────────────────────────────────────
        content = tk.Frame(body, bg=C["bg"])
        content.pack(fill="both", expand=True)

        # ── TOOLBAR CARD ──────────────────────────────────────────────────────
        toolbar_card = tk.Frame(content, bg=C["card"],
                                highlightthickness=1,
                                highlightbackground=C["border"])
        toolbar_card.pack(fill="x", padx=14, pady=(10, 0))
        tb = tk.Frame(toolbar_card, bg=C["card"])
        tb.pack(fill="x", padx=16, pady=12)

        tk.Label(tb, text="URL", font=("Segoe UI", 9, "bold"),
                 bg=C["card"], fg=C["muted"]).pack(side="left")
        self.url_var = tk.StringVar(value="https://")
        url_e = tk.Entry(tb, textvariable=self.url_var,
                         font=("Segoe UI", 11), relief="flat",
                         bg="#F8FAFC", fg=C["text"],
                         insertbackground=C["brand"],
                         highlightthickness=1,
                         highlightbackground=C["border"],
                         highlightcolor=C["brand"], width=42)
        url_e.pack(side="left", padx=(6, 14), ipady=5)
        url_e.bind("<Return>", lambda e: self._start_crawl())

        tk.Label(tb, text="Max Pages", font=("Segoe UI", 9, "bold"),
                 bg=C["card"], fg=C["muted"]).pack(side="left")
        self.max_pages_var = tk.StringVar(value="200")
        tk.Entry(tb, textvariable=self.max_pages_var, width=6,
                 font=("Segoe UI", 11), relief="flat", bg="#F8FAFC", fg=C["text"],
                 highlightthickness=1, highlightbackground=C["border"],
                 highlightcolor=C["brand"]).pack(side="left", padx=(6, 14), ipady=5)

        tk.Label(tb, text="Depth", font=("Segoe UI", 9, "bold"),
                 bg=C["card"], fg=C["muted"]).pack(side="left")
        self.max_depth_var = tk.StringVar(value="5")
        tk.Entry(tb, textvariable=self.max_depth_var, width=4,
                 font=("Segoe UI", 11), relief="flat", bg="#F8FAFC", fg=C["text"],
                 highlightthickness=1, highlightbackground=C["border"],
                 highlightcolor=C["brand"]).pack(side="left", padx=(6, 14), ipady=5)

        self.robots_var = tk.BooleanVar(value=True)
        tk.Checkbutton(tb, text="Respect robots.txt",
                       variable=self.robots_var,
                       font=("Segoe UI", 9), bg=C["card"], fg=C["muted"],
                       activebackground=C["card"], selectcolor=C["card"],
                       relief="flat", cursor="hand2").pack(side="left", padx=(0, 16))

        self.start_btn = self._pill_btn(tb, "▶  Start Crawl",
                                        C["brand"], "#FFFFFF", C["brand2"],
                                        self._start_crawl)
        self.start_btn.pack(side="left", padx=(0, 6))

        self.stop_btn = self._pill_btn(tb, "⏹  Stop",
                                       C["danger"], "#FFFFFF", "#B91C1C",
                                       self._stop_crawl)
        self.stop_btn.pack(side="left")
        self.stop_btn.config(state="disabled", bg="#E5E7EB",
                             fg="#9CA3AF", activebackground="#E5E7EB")

        # Progress row
        prog_row = tk.Frame(toolbar_card, bg=C["card"])
        prog_row.pack(fill="x", padx=16, pady=(0, 12))
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(
            prog_row, variable=self.progress_var, maximum=100,
            style="TProgressbar", length=100)
        self.progress_bar.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.prog_label = tk.Label(prog_row, text="Ready",
                                   font=("Segoe UI", 9), bg=C["card"], fg=C["muted"])
        self.prog_label.pack(side="right")

        # ── STATS ROW ─────────────────────────────────────────────────────────
        self._stat_vars = {}
        stats_frame = tk.Frame(content, bg=C["bg"])
        stats_frame.pack(fill="x", padx=10, pady=(10, 0))
        for col, (label, key, icon, color) in enumerate([
            ("Crawled",     "pages",    "📄", C["brand"]),
            ("Issues",      "issues",   "⚠️", C["danger"]),
            ("Broken",      "broken",   "❌", C["danger"]),
            ("No Title",    "no_title", "🏷️", C["warning"]),
            ("No Desc",     "no_desc",  "📝", C["warning"]),
            ("No Alt Text", "no_alt",   "🖼️", C["warning"]),
        ]):
            stats_frame.columnconfigure(col, weight=1)
            cf = tk.Frame(stats_frame, bg=C["bg"])
            cf.grid(row=0, column=col, sticky="nsew", padx=4)
            card = tk.Frame(cf, bg=C["card"], highlightthickness=1,
                            highlightbackground=C["border"])
            card.pack(fill="both", expand=True)
            tk.Label(card, text=icon, font=("Segoe UI", 16),
                     bg=C["card"], fg=color).pack(side="left", padx=(12, 8), pady=12)
            vf = tk.Frame(card, bg=C["card"])
            vf.pack(side="left", pady=8)
            var = tk.StringVar(value="0")
            self._stat_vars[key] = var
            tk.Label(vf, textvariable=var, font=("Segoe UI", 14, "bold"),
                     bg=C["card"], fg=C["text"]).pack(anchor="w")
            tk.Label(vf, text=label, font=("Segoe UI", 8),
                     bg=C["card"], fg=C["muted"]).pack(anchor="w")

        # ── TABS AREA ─────────────────────────────────────────────────────────
        tabs_container = tk.Frame(content, bg=C["bg"])
        tabs_container.pack(fill="both", expand=True, padx=14, pady=10)
        
        tabs_header = tk.Frame(tabs_container, bg=C["bg"])
        tabs_header.pack(fill="x", pady=(0, 6))
        self._tab_label_var = tk.StringVar(value="All Pages")
        tk.Label(tabs_header, textvariable=self._tab_label_var,
                 font=("Segoe UI", 12, "bold"), bg=C["bg"], fg=C["text"]).pack(side="left")
        self._row_count_var = tk.StringVar(value="")
        tk.Label(tabs_header, textvariable=self._row_count_var,
                 font=("Segoe UI", 9), bg=C["bg"], fg=C["muted"]).pack(side="left", padx=(4,0))
                 
        self.search_var = tk.StringVar()
        s_entry = tk.Entry(tabs_header, textvariable=self.search_var,
                           font=("Segoe UI", 10), relief="flat",
                           bg=C["card"], fg=C["text"], width=24,
                           highlightthickness=1, highlightbackground=C["border"],
                           highlightcolor=C["brand"])
        s_entry.pack(side="right", ipady=3, ipadx=4)
        s_entry.bind("<KeyRelease>", lambda e: self._apply_search())
        tk.Label(tabs_header, text="🔍", bg=C["bg"], fg=C["muted"]).pack(side="right", padx=6)

        container = tk.Frame(tabs_container, bg=C["border"], bd=1)
        container.pack(fill="both", expand=True)

        self._frames = {}
        self._trees = {}
        for icon, label in SIDEBAR_ITEMS:
            f = tk.Frame(container, bg=C["card"])
            self._frames[label] = f
            self._trees[label] = self._build_tree_frame(f, TAB_COLUMNS.get(label, []))
        self._frames["All Pages"].place(relx=0, rely=0, relwidth=1, relheight=1)

        # ── STATUS BAR ────────────────────────────────────────────────────────
        statusbar = tk.Frame(self, bg="#1E2434", height=24)
        statusbar.pack(fill="x", side="bottom")
        statusbar.pack_propagate(False)
        self.status_var = tk.StringVar(value="  Ready.")
        tk.Label(statusbar, textvariable=self.status_var,
                 font=("Segoe UI", 8), bg="#1E2434", fg="#94A3B8",
                 anchor="w").pack(side="left", fill="x", padx=8)
        tk.Label(statusbar,
                 text="Boost It Local v2.0  ·  by Boost It Junior",
                 font=("Segoe UI", 8), bg="#1E2434",
                 fg="#475569").pack(side="right", padx=12)

        self._select_tab("All Pages")

    def _pill_btn(self, parent, text, bg, fg, abg, cmd):
        b = tk.Button(parent, text=text, font=("Segoe UI", 9, "bold"),
                      bg=bg, fg=fg, activebackground=abg, activeforeground="#FFFFFF",
                      relief="flat", bd=0, padx=14, pady=5, cursor="hand2", command=cmd)
        b.bind("<Enter>", lambda e: b.config(bg=abg))
        b.bind("<Leave>", lambda e: b.config(bg=bg) if b["state"]=="normal" else None)
        return b

    def _make_sidebar_btn(self, parent, icon, label):
        frame = tk.Frame(parent, bg=C["sidebar"], cursor="hand2")
        frame.pack(fill="x", padx=8, pady=2)
        icon_lbl = tk.Label(frame, text=icon, font=("Segoe UI", 13),
                            bg=C["sidebar"], fg="#94A3B8", width=2)
        icon_lbl.pack(side="left", padx=(8, 4), pady=8)
        name_lbl = tk.Label(frame, text=label, font=("Segoe UI", 10),
                            bg=C["sidebar"], fg="#CBD5E1", anchor="w")
        name_lbl.pack(side="left", fill="x", expand=True)
        badge_var = tk.StringVar(value="")
        self._badge_vars[label] = badge_var
        badge_lbl = tk.Label(frame, textvariable=badge_var,
                             font=("Segoe UI", 8, "bold"),
                             bg="#312E81", fg="#A5B4FC", padx=5, pady=1)
        badge_lbl.pack(side="right", padx=(0, 8))
        self._sidebar_btns[label] = (frame, icon_lbl, name_lbl)
        for w in (frame, icon_lbl, name_lbl):
            w.bind("<Button-1>", lambda e, l=label: self._select_tab(l))
        frame.bind("<Enter>",
            lambda e, f=frame, i=icon_lbl, n=name_lbl: [
                w.config(bg=C["sidebar2"]) for w in (f, i, n)])
        frame.bind("<Leave>",
            lambda e, l=label, f=frame, i=icon_lbl, n=name_lbl:
                self._sb_restore(l, f, i, n))

    def _sb_restore(self, label, frame, icon_lbl, name_lbl):
        is_active = label == self._active
        bg = "#312E81" if is_active else C["sidebar"]
        fg = "#FFFFFF"  if is_active else "#CBD5E1"
        for w in (frame, icon_lbl, name_lbl): w.config(bg=bg)
        name_lbl.config(fg=fg)

    def _select_tab(self, label):
        self._active = label
        self._tab_label_var.set(label)
        self.search_var.set("")
        for lbl, (frame, icon_lbl, name_lbl) in self._sidebar_btns.items():
            is_active = lbl == label
            bg = "#312E81" if is_active else C["sidebar"]
            fg = "#FFFFFF"  if is_active else "#CBD5E1"
            for w in (frame, icon_lbl, name_lbl): w.config(bg=bg)
            name_lbl.config(fg=fg)
        for lbl, f in self._frames.items(): f.place_forget()
        self._frames[label].place(relx=0, rely=0, relwidth=1, relheight=1)
        self._apply_search()

    def _build_tree_frame(self, parent, columns):
        col_ids = [c[1] for c in columns]
        tree = ttk.Treeview(parent, columns=col_ids, show="headings",
                            style="T.Treeview", selectmode="browse")
        vsb = ttk.Scrollbar(parent, orient="vertical",   command=tree.yview)
        hsb = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right",  fill="y")
        hsb.pack(side="bottom", fill="x")
        tree.pack(fill="both",  expand=True)
        tree.tag_configure("err",  background=C["row_err"],  foreground="#991B1B")
        tree.tag_configure("warn", background=C["row_warn"], foreground="#92400E")
        tree.tag_configure("info", background=C["row_info"], foreground="#1E40AF")
        tree.tag_configure("ok",   background=C["card"],     foreground=C["text"])
        tree.tag_configure("alt",  background=C["row_alt"],  foreground=C["text"])
        for label, col_id, width, anchor in columns:
            tree.heading(col_id, text=label,
                         command=lambda c=col_id, t=tree: self._sort_tree(t, c))
            tree.column(col_id, width=width, anchor=anchor,
                        stretch=False, minwidth=40)
        tree.bind("<Double-1>", lambda e, t=tree: self._open_detail(t))
        tree.bind("<Return>",   lambda e, t=tree: self._open_detail(t))
        return tree

    def _export_csv(self):
        if not self.db_engine:
            messagebox.showinfo("Export", "Nothing to export yet.")
            return
        fp = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Export CSV"
        )
        if not fp: return
        try:
            export_to_csv(self.db_engine.db_path, fp)
            messagebox.showinfo("Success", "Exported successfully.")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to export: {e}")

    def _schedule_ui_tick(self):
        self._drain_ui_events()
        self.after(100, self._schedule_ui_tick)

    def _drain_ui_events(self):
        updates = False
        count = 0
        while not self.ui_queue.empty() and count < 100:
            try:
                event = self.ui_queue.get_nowait()
            except queue.Empty:
                break
                
            if event["type"] == "PAGE_AUDITED":
                self.stat_pages += 1
                self.stat_issues += event.get("issue_count", 0)
                if event.get("status_code", 0) >= 400 or event.get("status_code", 0) == 0:
                    self.stat_broken += 1
                if not event.get("title"):
                    self.stat_no_title += 1
                if not event.get("meta_description"):
                    self.stat_no_desc += 1
                self.stat_no_alt += event.get("images_without_alt", 0)

                self.badge_counts["All Pages"] += 1
                if event.get("issue_count", 0) > 0: self.badge_counts["Issues Only"] += 1
                if event.get("title_issue") or event.get("meta_description_issue"): self.badge_counts["Meta"] += 1
                if event.get("heading_issue"): self.badge_counts["Headings"] += 1
                if event.get("images_without_alt", 0) > 0: self.badge_counts["Images"] += 1
                if event.get("redirect_url"): self.badge_counts["Links"] += 1
                if not event.get("is_indexable"): self.badge_counts["Technical"] += 1

                try:    mp = int(self.max_pages_var.get())
                except: mp = 200
                crawled = event["crawled"]
                pct = min(100, crawled / max(mp, 1) * 100)
                self.progress_var.set(pct)
                self.prog_label.config(
                    text=f"Crawled {crawled}  ·  Queued {event['queued']}  ·  {self.stat_issues} issues")
                updates = True
            count += 1
            
        if updates:
            self._stat_vars["pages"].set(str(self.stat_pages))
            self._stat_vars["issues"].set(str(self.stat_issues))
            self._stat_vars["broken"].set(str(self.stat_broken))
            self._stat_vars["no_title"].set(str(self.stat_no_title))
            self._stat_vars["no_desc"].set(str(self.stat_no_desc))
            self._stat_vars["no_alt"].set(str(self.stat_no_alt))
            
            for label, var in self._badge_vars.items():
                n = self.badge_counts.get(label, 0)
                # Internal links logic requires full DB query in actual app to be accurate on a per-link basis, 
                # but we will just leave it empty or update it lazily.
                var.set(str(n) if n > 0 else "")

    def _start_crawl(self):
        url = self.url_var.get().strip()
        if not url.startswith("http"):
            messagebox.showerror("Error", "Please enter a valid URL starting with http:// or https://")
            return

        self._is_crawl = True
        
        self.db_engine = SqliteStorageEngine("audit_session.db")
        while not self.ui_queue.empty(): self.ui_queue.get()
        
        self.stat_pages = 0
        self.stat_issues = 0
        self.stat_broken = 0
        self.stat_no_title = 0
        self.stat_no_desc = 0
        self.stat_no_alt = 0
        self.badge_counts = {k: 0 for k in self.badge_counts}
        
        for tree in self._trees.values(): tree.delete(*tree.get_children())
        self.start_btn.config(state="disabled", bg="#9CA3AF")
        self.stop_btn.config(state="normal", bg=C["danger"], fg="#FFFFFF", activebackground="#B91C1C")
        self._export_btn_sidebar.config(state="disabled", bg="#334155", fg="#64748B")
        self.progress_var.set(0)
        self.prog_label.config(text="Initialising crawl…")
        self.status_var.set("  Crawling…")
        try:    mp = int(self.max_pages_var.get())
        except: mp = 200
        try:    md = int(self.max_depth_var.get())
        except: md = 5
        crawl(url, mp, md, self.robots_var.get(), 16, self.db_engine, self.ui_queue, self._on_done)

    def _stop_crawl(self):
        stop_crawl()
        self.stop_btn.config(state="disabled", bg="#E5E7EB",
                             fg="#9CA3AF", activebackground="#E5E7EB", text="Stopping…")

    def _on_done(self, total, stopped):
        self.after(0, self._finish, total, stopped)

    def _finish(self, total, stopped):
        self.start_btn.config(state="normal", bg=C["brand"])
        self.stop_btn.config(state="disabled", bg="#E5E7EB",
                             fg="#9CA3AF", activebackground="#E5E7EB", text="⏹  Stop")
        self._export_btn_sidebar.config(state="normal", bg="#312E81", fg="#A5B4FC")
        self.progress_var.set(100)
        word = "Stopped after" if stopped else "Complete —"
        msg = f"{word} {total} pages  ·  {self.stat_issues} issues found"
        self.prog_label.config(text=msg)
        self.status_var.set(f"  {msg}")
        self._apply_search()

    def _apply_search(self):
        tab = self._active
        tree = self._trees.get(tab)
        if not tree or not self.db_engine: return
        
        q = self.search_var.get().strip().lower()
        tree.delete(*tree.get_children())
        
        try:
            conn = sqlite3.connect(self.db_engine.db_path)
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            
            # Very basic search implementation for Phase 1
            if tab == "Internal Links":
                query = "SELECT p.url as source_url, l.target_url, l.anchor_text, l.rel FROM link_edges l JOIN pages p ON l.source_page_id = p.id WHERE l.is_internal = 1"
                if q: query += " AND (source_url LIKE ? OR l.target_url LIKE ? OR l.anchor_text LIKE ?)"
                args = (f"%{q}%", f"%{q}%", f"%{q}%") if q else ()
            elif tab == "Images":
                query = "SELECT p.url, i.image_url, i.alt_text, i.size_bytes, i.issue FROM image_assets i JOIN pages p ON i.source_page_id = p.id"
                if q: query += " WHERE p.url LIKE ? OR i.image_url LIKE ? OR i.alt_text LIKE ?"
                args = (f"%{q}%", f"%{q}%", f"%{q}%") if q else ()
            elif tab == "Issues Only":
                query = "SELECT * FROM pages WHERE issue_count > 0"
                if q: query += " AND (url LIKE ? OR issues LIKE ?)"
                args = (f"%{q}%", f"%{q}%") if q else ()
            else:
                query = "SELECT * FROM pages"
                if q: query += " WHERE url LIKE ? OR title LIKE ?"
                args = (f"%{q}%", f"%{q}%") if q else ()
                
            query += f" ORDER BY {self._sort_col} {'DESC' if self._sort_rev else 'ASC'} LIMIT 1000"
            
            cur.execute(query, args)
            idx = 0
            for row in cur:
                r = dict(row)
                cols = TAB_COLUMNS.get(tab, [])
                vals = tuple(_fmt(r.get(c[1], "")) for c in cols)
                if tab in ["Internal Links", "Images"]:
                    tag = "alt" if idx % 2 == 0 else "ok"
                    if tab == "Images" and r.get("issue"): tag = "err"
                else:
                    tag = _row_tag(r)
                    if tag == "ok" and idx % 2 == 0: tag = "alt"
                tree.insert("", "end", values=vals, tags=(tag,))
                idx += 1
            conn.close()
        except Exception as e:
            print(e)
            
        n = len(tree.get_children())
        self._row_count_var.set(f"  ({n}{'+' if n==1000 else ''} rows)")

    def _sort_tree(self, tree, col):
        self._sort_col = col
        self._sort_rev = not self._sort_rev
        self._apply_search()

    def _open_detail(self, tree):
        pass # Detail view logic left minimal for this chunk size, it would require a DB fetch by URL.

if __name__ == "__main__":
    app = App()
    app.mainloop()
''')
