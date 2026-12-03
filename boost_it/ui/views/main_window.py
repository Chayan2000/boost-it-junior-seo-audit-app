import os
import shutil
# main.py - Boost It Local v2: Windows SEO Audit Tool (Improved UI/UX)
import sys, os, threading, queue, sqlite3, tkinter as tk
import ipaddress, re
import html as _html_mod
from urllib.parse import urlsplit
from tkinter import filedialog, messagebox, ttk

import sys
import os
import shutil

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), relative_path)

import customtkinter as ctk
from boost_it import __version__
from boost_it.ui.components.settings_dialog import SettingsDialog, load_settings, save_settings
from boost_it.ui.components.tooltip import Tooltip, HeadingTooltip
from boost_it.ui.fonts import fs, cfs
from boost_it.ui.help_text import (TOOLBAR_HELP, STAT_HELP, NAV_HELP, COLUMN_HELP, SCORE_HELP_INTRO,
                                   NAV_BADGE_HELP, STAT_UNITS, SCORE_FAMILY_NAMES)
from boost_it.controllers.dashboard_controller import DashboardController
from boost_it.repositories.log_repository import LogRepository

from crawler import crawl, stop_crawl, pause_crawl, resume_crawl
from exporter import (export_to_csv, export_to_excel, export_records_to_csv,
                      export_records_to_excel)
from boost_it.repositories.database import DuckDBStorageEngine

# ─── Theme ────────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme(resource_path("theme_bw.json"))

# ─── Palette ──────────────────────────────────────────────────────────────────
C = {
    "brand":    "#F5F5F5",
    "brand2":   "#D4D4D8",
    "success":  "#FFFFFF",
    "danger":   "#FFFFFF",
    "warning":  "#FFFFFF",
    "info":     "#FFFFFF",
    "bg":       "#000000",
    "sidebar":  "#0A0A0C",
    "sidebar2": "#19191E",
    "card":     "#101014",
    "card2":    "#18181C",
    "input":    "#0E0E11",
    "border":   "#52525B",
    "text":     "#F4F4F5",
    "top_bg":   "#18181C",
    "muted":    "#92929B",
    "row_alt":  "#000000",
    "row_err":  "#2B1A1A",   # High-contrast dark red for errors
    "row_warn": "#242118",   # Muted amber slate for warnings
    "row_info": "#151518",   # Neutral slate for notices
    "row_sel":  "#27272A",
}

# ─── Column definitions ───────────────────────────────────────────────────────
TAB_COLUMNS = {
    "Sitemaps": [
        ("TARGET URL", "url",                    430, "w"),
        ("Inlinks",    "inlinks",                 70, "center"),
        ("Status",     "status_code",             68, "center"),
        ("Is Orphan",  "is_orphan",              120, "center"),
        ("Issues",     "issues",                 350, "w"),
    ],
    "All Pages": [
        ("TARGET URL", "url",                    350, "w"),
        ("Section",    "page_group",              110, "w"),
        ("Inlinks",    "inlinks",                 70, "center"),
        ("Depth",      "crawl_depth",             60, "center"),
        ("Status",     "status_code",             68, "center"),
        ("PAGE TITLE", "title",                  250, "w"),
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
    "Errors": [
        ("URL",        "url",         360, "w"),
        ("Status",     "status_code",  68, "center"),
        ("Details",    "issues",      540, "w"),
    ],
    "Warnings": [
        ("URL",        "url",         360, "w"),
        ("Status",     "status_code",  68, "center"),
        ("Details",    "issues",      540, "w"),
    ],
    "Notices": [
        ("URL",        "url",         360, "w"),
        ("Status",     "status_code",  68, "center"),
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
    "External Links": [
        ("Target URL",  "target_url",      320, "w"),
        ("Status",      "status_code",      70, "center"),
        ("Anchor Text", "anchor_text",     150, "w"),
        ("Rel",         "rel",              80, "center"),
        ("Source URL",  "source_url",      300, "w"),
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


from boost_it.domain.how_to_fix_guides import HOW_TO_FIX_GUIDES
from boost_it.domain.health_score import compute_health_score, score_label, score_breakdown


SIDEBAR_ITEMS = [
    ("\uE9D9", "Issues Dashboard"),   # Alert / Shield
    ("\uE7C3", "All Pages"),          # Page
    ("\uE71C", "Issues Only"),        # Warning badge
    ("\uE711", "Errors"),             # Error / X circle
    ("\uE7BA", "Warnings"),           # Warning triangle
    ("\uE946", "Notices"),            # Info circle
    ("\uE8D2", "Meta"),               # Tag / label
    ("\uE7B3", "Headings"),           # Font / text
    ("\uEB9F", "Images"),             # Image / photo
    ("\uE71B", "Links"),              # Link / chain
    ("\uE8AB", "Internal Links"),     # Arrows / navigate
    ("\uE713", "Technical"),          # Settings / wrench
    ("\uE8C8", "Duplicates"),         # Copy / duplicate
    ("\uE81C", "Server Logs"),        # Clock / log
]

NAV_LABELS = {
    "Issues Dashboard": "Issues & Overview",
    "Meta": "Meta Directives",
    "Headings": "Headings (H1-H6)",
    "Images": "Images & Alt Text",
    "Links": "Links & Anchors",
    "Internal Links": "Internal Linking",
    "External Links": "External Links",
    "Technical": "Technical SEO",
    "Sitemaps": "Sitemaps & Orphans",
    "Duplicates": "Duplicate Content",
    "Server Logs": "Server Logs",
}

def _row_tag(row_dict):
    """Colour a row by the worst severity it actually carries.

    The previous version keyed off issue_count (>=3 warn, 1-2 info), so a page
    with one [Error] was painted as "info" and a page with three notices as
    "warn" — severity colour was effectively random.
    """
    c = row_dict.get("status_code", 0) or 0
    issues = str(row_dict.get("issues") or "")
    if c >= 400 or c == 0 or "[Error]" in issues:
        return "err"
    if "[Warning]" in issues or "[Orphan]" in issues:
        return "warn"
    if "[Notice]" in issues:
        return "info"
    return "ok"

def _table_row_tag(tab, row, idx):
    """Row colour tag for a table view (shared by the full load and the live refresh)."""
    if tab in ("Internal Links", "Images"):
        if tab == "Images" and row.get("issue"):
            return "err"
        return "alt" if idx % 2 == 0 else "ok"
    tag = _row_tag(row)
    if tag == "ok" and idx % 2 == 0:
        tag = "alt"
    return tag


def _fmt(val):
    if isinstance(val, bool): return "Yes" if val else "No"
    return str(val) if val is not None else ""


def _safe_filename(text):
    """A host or domain made safe as part of a Windows file name.

    "localhost:8000" used to become "localhost:8000_<time>.seospider". On NTFS a
    colon names an alternate data stream, so the audit was written into a hidden
    stream of a file called "localhost" and never appeared in Saved Crawls.
    Dots become underscores as before ("example_com"); anything else outside
    letters, digits, "-" and "_" (":", "[", "]", "\\", "/", ...) does too.
    """
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", str(text or "")).strip("_")
    return cleaned or "site"


def _report_esc(value):
    """Escape text for the HTML/PDF report, quotes included.

    Crawled URLs and issue text come from the site being audited. The report used
    to escape only < and > (and the noindex list nothing at all), so a link such as
    /a'onmouseover='alert(1)'x or /x<script>…</script> on an audited site ran
    JavaScript when the report, or the client zip, was opened.
    """
    return _html_mod.escape("" if value is None else str(value), quote=True)


def _report_link(url):
    """A report link for a crawled URL: escaped, and only for http(s) URLs."""
    text = _report_esc(url)
    if str(url or "").lower().startswith(("http://", "https://")):
        return f"<a href='{text}' target='_blank' rel='noopener noreferrer'>{text}</a>"
    return text


def _plural(n, word, plural=None):
    """'1 page', '2 pages', '1,200 pages' — avoids '1 pages' / '1 errors' in the UI."""
    try:
        n_txt = f"{int(n):,}"
        one = int(n) == 1
    except (TypeError, ValueError):
        n_txt, one = str(n), False
    return f"{n_txt} {word if one else (plural or word + 's')}"


_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")
# Hostnames that are almost always served over plain HTTP on a developer's machine or LAN.
_LOCAL_SUFFIXES = (".localhost", ".local", ".test")


def _is_local_host(host):
    """True for localhost, loopback/private/link-local IPs and *.localhost / *.local / *.test."""
    host = (host or "").lower().strip("[]").rstrip(".")
    if not host:
        return False
    if host in ("localhost", "0.0.0.0") or host.endswith(_LOCAL_SUFFIXES):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified


def _with_scheme(url):
    """Add a scheme to an address typed without one.

    Local addresses (localhost:8000, 127.0.0.1, 192.168.x.x, mysite.test) get
    http://, because local dev servers rarely serve HTTPS and an https:// guess made
    every such crawl fail. Everything else gets https://. Addresses that already have
    a scheme are left alone. (The old `startswith("http")` check also mistook bare
    hosts like "httpbin.org" for full URLs.)
    """
    url = (url or "").strip()
    if not url or _SCHEME_RE.match(url):
        return url
    host = urlsplit("//" + url).hostname or ""
    return ("http://" if _is_local_host(host) else "https://") + url


# Severity pill shown on each Issues & Overview card: (label, background, foreground).
SEVERITY_PILLS = {
    "Error":   ("ERROR",   C["row_err"],  "#FCA5A5"),
    "Warning": ("WARNING", C["row_warn"], "#FCD34D"),
    "Notice":  ("NOTICE",  C["row_info"], C["muted"]),
}

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Boost It Junior  -  SEO Audit Tool")
        
        # Default geometry & minsize (centered)
        w, h = 1380, 820
        ws = self.winfo_screenwidth()
        hs = self.winfo_screenheight()
        x = max(0, int((ws/2) - (w/2)))
        y = max(0, int((hs/2) - (h/2)))
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(1000, 620)
        self.configure(fg_color=C["bg"])
        
        # Open maximized by default (Windows)
        try:
            self.after(10, lambda: self.state("zoomed"))
        except Exception:
            pass


        try:
            self.iconbitmap(resource_path("icons/icon.ico"))
        except Exception:
            pass
        try:
            _img = tk.PhotoImage(file=resource_path("icons/icon128.png"))
            self.iconphoto(True, _img)
        except Exception:
            pass

        try:
            self.db_engine = DuckDBStorageEngine(os.path.join(os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior'), "audit_session.duckdb"), reset=True)
        except Exception:
            self.db_engine = None
        self.ui_queue = queue.Queue()
        self._is_crawl = False
        self._sort_rev = False
        self._sort_col = "url"
        self._active   = "All Pages"
        
        self.stat_pages = 0
        self.stat_errors = 0
        self.stat_warnings = 0
        self.stat_notices = 0
        self.stat_broken = 0
        
        
        self.stat_no_alt = 0
        self._health_score = 0          # Feature: Site Health Score
        self._noindex_count = 0         # Feature: Noindex Warning Modal
        self._is_quick_scan = False     # Feature: Quick Scan Mode
        
        self.badge_counts = {k: 0 for k in [i[1] for i in SIDEBAR_ITEMS] + ["Sitemaps"]}
        self._search_timer = None

        self._apply_style()
        self._build()
        self._schedule_ui_tick()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._bind_shortcuts()


    def _bind_shortcuts(self):
        self.bind("<Escape>", lambda e: self.focus_set())
        self.bind("<Control-f>", self._focus_search)
        self.bind("<Control-Return>", lambda e: self._start_crawl())

    def _focus_search(self, event=None):
        # Depending on the active tab, focus the right search entry
        if self._active == "Server Logs":
            # wait, log search entry is not saved as instance var, let's just focus normal search
            pass
        if hasattr(self, "_search_entry"):
            self._search_entry.focus()
            self._search_entry.select_range(0, "end")

    def _on_close(self):
        try:
            if self._is_crawl:
                try:
                    stop_crawl()
                    if hasattr(self, "_crawl_thread") and self._crawl_thread and self._crawl_thread.is_alive():
                        self._crawl_thread.join(timeout=2.0)
                except Exception:
                    pass
            if self._search_timer:
                try:
                    self.after_cancel(self._search_timer)
                except Exception:
                    pass
            if hasattr(self, "_log_search_timer") and self._log_search_timer:
                try:
                    self.after_cancel(self._log_search_timer)
                except Exception:
                    pass
            if self.db_engine:
                try:
                    self.db_engine.stop_and_flush()
                except Exception:
                    pass
                try:
                    if hasattr(self.db_engine, "_main_conn") and self.db_engine._main_conn:
                        self.db_engine._main_conn.execute("CHECKPOINT")
                except Exception:
                    pass
                try:
                    self.db_engine.close()
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self.destroy()

    def _apply_style(self):
        s = ttk.Style()
        s.theme_use("default")
        # Table text one step above body text; row height follows the font size.
        s.configure("Treeview", font=("Segoe UI", fs(11)), rowheight=fs(11) * 3)
        s.configure("Treeview.Heading", font=("Segoe UI", fs(10), "bold"))
        s.configure("T.Treeview",
            font=("Segoe UI", fs(11)), rowheight=fs(11) * 3,
            fieldbackground=C["card"], background=C["card"],
            foreground=C["text"], borderwidth=0, relief="flat")
        s.configure("T.Treeview.Heading",
            font=("Segoe UI", fs(10), "bold"),
            background="#0C0C0F", foreground="#A1A1AA",
            relief="flat", borderwidth=0, padding=(8, 8))
        s.map("T.Treeview",
            background=[("selected", C["row_sel"])],
            foreground=[("selected", C["brand"])])
        s.map("T.Treeview.Heading",
            background=[("active", C["card2"])])
        s.configure("TProgressbar",
            troughcolor=C["input"], background=C["brand"],
            thickness=12, borderwidth=0)

    def _build(self):
        # ── TOP BAR ───────────────────────────────────────────────────────────
        topbar = tk.Frame(self, bg=C["sidebar"], height=58)
        topbar.pack(fill="x", side="top")
        topbar.pack_propagate(False)
        logo_f = tk.Frame(topbar, bg=C["sidebar"])
        logo_f.pack(side="left", padx=(18, 0))
        try:
            from PIL import Image, ImageTk
            logo_path = resource_path("icons/logo.png")
            img = Image.open(logo_path)
            self._logo_img = ctk.CTkImage(img, size=(32, 32))
            ctk.CTkLabel(logo_f, text="", image=self._logo_img, fg_color=C["sidebar"], bg_color=C["sidebar"]).pack(side="left")
            self._icon_img = ImageTk.PhotoImage(img)
            self.iconphoto(True, self._icon_img)
        except Exception:
            tk.Label(logo_f, text="*", font=("Segoe UI", fs(22)),
                     bg=C["sidebar"], fg=C["brand"]).pack(side="left")

        tk.Label(logo_f, text="Boost It Junior", font=("Segoe UI", fs(12), "bold"),
                 bg=C["sidebar"], fg="#FFFFFF").pack(side="left", padx=(6, 0))
        _ver_lbl = tk.Label(logo_f, text=f"v{__version__}", font=("Segoe UI", fs(8, small=True), "bold"),
                            bg="#24242A", fg="#F4F4F5", padx=7, pady=4, cursor="hand2")
        _ver_lbl.pack(side="left", padx=(8, 0))
        _ver_lbl.bind("<Button-1>", lambda _e: self._show_about())
        Tooltip(_ver_lbl, TOOLBAR_HELP["version"])
        tk.Label(topbar, text="|", font=("Segoe UI", fs(13)), bg=C["sidebar"], fg=C["border"]).pack(side="left", padx=20)
        self._topbar_domain_var = tk.StringVar(value="  No audit loaded  ")
        self._topbar_domain_btn = ctk.CTkButton(topbar, textvariable=self._topbar_domain_var,
                                                 font=("Cascadia Mono", cfs(9), "bold"),
                                                 fg_color=C["card2"], hover_color="#24242A", text_color=C["muted"],
                                                 height=28, width=178, corner_radius=7)
        self._topbar_domain_btn.pack(side="left")



        # Settings button
        self._settings_btn = ctk.CTkButton(topbar, text="⚙ Settings", font=("Segoe UI", cfs(9), "bold"),
                                           fg_color=C["card2"], hover_color="#24242A", text_color=C["muted"],
                                           height=28, width=80, corner_radius=7, command=self._open_settings)
        self._settings_btn.pack(side="left", padx=(10, 0))
        Tooltip(self._settings_btn, TOOLBAR_HELP["settings"])
        Tooltip(self._topbar_domain_btn, TOOLBAR_HELP["domain"])

        self._topbar_pages_var = tk.StringVar(value="")
        self._topbar_pages_lbl = tk.Label(topbar, textvariable=self._topbar_pages_var,
                                           font=("Cascadia Mono", fs(8, small=True), "bold"),
                                           bg=C["card2"], fg=C["text"], padx=10, pady=6)

        def _toggle_pages_pill(*_a):
            try:
                if self._topbar_pages_var.get():
                    if not self._topbar_pages_lbl.winfo_manager():
                        self._topbar_pages_lbl.pack(side="right", padx=(8, 18))
                elif self._topbar_pages_lbl.winfo_manager():
                    self._topbar_pages_lbl.pack_forget()
            except Exception:
                pass
        self._topbar_pages_var.trace_add("write", _toggle_pages_pill)
        self._topbar_duration_var = tk.StringVar(value="")
        tk.Label(topbar, textvariable=self._topbar_duration_var, font=("Cascadia Mono", fs(8, small=True)),
                 bg=C["sidebar"], fg=C["muted"]).pack(side="right")

        # ── Health Score Badge (right side of topbar) ─────────────────────────
        self._health_score_var = tk.StringVar(value="")
        self._health_score_lbl = tk.Label(
            topbar, textvariable=self._health_score_var,
            font=("Cascadia Mono", fs(9), "bold"),
            bg=C["sidebar"], fg="#71717A",
            padx=12, pady=6, cursor="hand2"
        )
        self._health_score_lbl.pack(side="right", padx=(0, 4))
        self._health_score_lbl.bind("<Button-1>", lambda e: self._select_tab("Issues Dashboard"))
        # "Main drag: …" caption, left of the badge: says why the score is what it is.
        self._score_caption_var = tk.StringVar(value="")
        self._score_caption_lbl = tk.Label(topbar, textvariable=self._score_caption_var,
                                           font=("Segoe UI", fs(10)), bg=C["sidebar"], fg=C["muted"],
                                           cursor="hand2")
        self._score_caption_lbl.pack(side="right", padx=(0, 10))
        self._score_caption_lbl.bind("<Button-1>", lambda e: self._select_tab("Issues Dashboard"))
        Tooltip([self._health_score_lbl, self._score_caption_lbl], self._score_tooltip_text)

        crawlbar = tk.Frame(self, bg=C["input"], height=58, highlightthickness=1,
                            highlightbackground=C["border"])
        crawlbar.pack(fill="x", side="top")
        crawlbar.pack_propagate(False)
        crawl_inner = tk.Frame(crawlbar, bg=C["input"])
        crawl_inner.pack(fill="x", padx=10, pady=10)
        # No fixed "https://" label in front of the box: it read as "https:// https://site.com"
        # once a full address was pasted. _start_crawl() adds a scheme via _with_scheme().
        self.url_var = tk.StringVar(value="")
        url_e = ctk.CTkEntry(crawl_inner, textvariable=self.url_var, placeholder_text="example.com", placeholder_text_color="#8B8B95",
                             font=("Cascadia Mono", cfs(11)), fg_color=C["input"], text_color=C["text"],
                             border_color=C["border"], border_width=1, height=36, corner_radius=0, width=160)
        url_e.pack(side="left", fill="x", expand=True, padx=(4, 8))
        url_e.bind("<Return>", lambda e: self._start_crawl())
        self._attach_hint(url_e, self.url_var, "Website address, e.g. example.com or localhost:8000")
        Tooltip(url_e, TOOLBAR_HELP["url"])
        pages_lbl = tk.Label(crawl_inner, text="Pages:", font=("Segoe UI", fs(9)), bg=C["input"], fg=C["muted"])
        pages_lbl.pack(side="left")
        self.max_pages_var = tk.StringVar(value="200")
        pages_e = ctk.CTkEntry(crawl_inner, textvariable=self.max_pages_var, width=64, height=36,
                     font=("Cascadia Mono", cfs(11), "bold"), fg_color=C["input"], text_color=C["text"],
                     border_color=C["border"], border_width=1, corner_radius=6)
        pages_e.pack(side="left", padx=(6, 10))
        Tooltip(pages_lbl, TOOLBAR_HELP["pages"])
        Tooltip(pages_e, TOOLBAR_HELP["pages"])
        depth_lbl = tk.Label(crawl_inner, text="Depth:", font=("Segoe UI", fs(9)), bg=C["input"], fg=C["muted"])
        depth_lbl.pack(side="left")
        self.max_depth_var = tk.StringVar(value="5")
        depth_e = ctk.CTkEntry(crawl_inner, textvariable=self.max_depth_var, width=52, height=36,
                     font=("Cascadia Mono", cfs(11), "bold"), fg_color=C["input"], text_color=C["text"],
                     border_color=C["border"], border_width=1, corner_radius=6)
        depth_e.pack(side="left", padx=(6, 10))
        Tooltip(depth_lbl, TOOLBAR_HELP["depth"])
        Tooltip(depth_e, TOOLBAR_HELP["depth"])
        self.robots_var = tk.BooleanVar(value=True)
        robots_cb = ctk.CTkCheckBox(crawl_inner, text="Robots.txt", variable=self.robots_var,
                        font=("Segoe UI", cfs(9)), text_color=C["text"], checkbox_width=16,
                        checkbox_height=16, border_width=1, corner_radius=4, fg_color=C["brand"],
                        checkmark_color="#111114",
                        hover_color=C["brand2"])
        robots_cb.pack(side="left", padx=(0, 12))
        Tooltip(robots_cb, TOOLBAR_HELP["robots"])
        # ── Scan controls ─────────────────────────────────────────────────────
        # One fixed slot: Start Full Scan + Quick Scan while idle, Pause + Stop while a
        # crawl runs (swapped by _update_action_states). Swapping inside a dedicated
        # frame keeps the controls in place; re-packing straight into crawl_inner would
        # append them after the Audits button.
        scan_slot = tk.Frame(crawl_inner, bg=C["input"])
        scan_slot.pack(side="left")
        self._idle_controls = tk.Frame(scan_slot, bg=C["input"])
        self._running_controls = tk.Frame(scan_slot, bg=C["input"])
        self.start_btn = ctk.CTkButton(self._idle_controls, text="Start Full Scan", font=("Segoe UI", cfs(10), "bold"),
                                       fg_color=C["brand"], text_color="#111114", hover_color=C["brand2"],
                                       corner_radius=7, width=120, height=36, cursor="hand2", command=self._start_crawl)
        self.start_btn.pack(side="left", padx=(0, 8))
        # ── Quick Scan Button (Feature 4) ─────────────────────────────────────
        self.quick_scan_btn = ctk.CTkButton(
            self._idle_controls, text="⚡ Quick Scan", font=("Segoe UI", cfs(10), "bold"),
            fg_color="#1C1C24", text_color="#F59E0B", hover_color="#27272A",
            corner_radius=7, width=110, height=36, cursor="hand2",
            command=self._quick_scan
        )
        self.quick_scan_btn.pack(side="left")
        self.pause_btn = ctk.CTkButton(self._running_controls, text_color_disabled="#52525B", text="Pause",
                                       font=("Segoe UI", cfs(10), "bold"), fg_color=C["card2"], text_color=C["text"],
                                       hover_color="#24242A", corner_radius=7, width=120, height=36,
                                       cursor="hand2", command=self._toggle_pause)
        self.pause_btn.pack(side="left", padx=(0, 8))
        self.stop_btn = ctk.CTkButton(self._running_controls, text_color_disabled="#52525B", text="Stop",
                                      font=("Segoe UI", cfs(10), "bold"), fg_color=C["brand"], text_color="#111114",
                                      hover_color=C["brand2"], corner_radius=7, width=110, height=36,
                                      cursor="hand2", command=self._stop_crawl)
        self.stop_btn.pack(side="left")
        Tooltip(self.start_btn, TOOLBAR_HELP["start"])
        Tooltip(self.quick_scan_btn, TOOLBAR_HELP["quick"])
        Tooltip(self.pause_btn, TOOLBAR_HELP["pause"])
        Tooltip(self.stop_btn, TOOLBAR_HELP["stop"])
        self._idle_controls.pack(side="left")

        # ── Audits menu: Saved Crawls / Save / Clear, out of the main row ─────
        self._audit_menu_btn = ctk.CTkButton(crawl_inner, text="Audits  ▾", font=("Segoe UI", cfs(10)),
                                             fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
                                             text_color_disabled="#52525B", corner_radius=7, width=96, height=36,
                                             cursor="hand2",
                                             command=lambda: self._popup_menu(self._audit_menu, self._audit_menu_btn, align_right=True))
        self._audit_menu_btn.pack(side="left", padx=(12, 0))
        self._audit_menu = self._make_menu()
        self._audit_menu.add_command(label="Saved Crawls…", command=self._show_saved_crawls)
        self._audit_menu.add_command(label="Save This Audit", command=self._save_audit)
        self._audit_menu.add_separator()
        self._audit_menu.add_command(label="Clear Audit…", command=self._confirm_clear_audit)
        self._audit_menu_idx = {"load": 0, "save": 1, "clear": 3}
        Tooltip(self._audit_menu_btn, lambda: TOOLBAR_HELP["audits_busy"]
                if getattr(self, "_is_crawl", False) else TOOLBAR_HELP["audits"])
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ctk.CTkProgressBar(crawlbar, variable=self.progress_var, height=3,
                                               progress_color=C["brand"], fg_color=C["input"])
        self.progress_bar.set(0)
        self.progress_bar.pack(side="bottom", fill="x")
        self.prog_pct_var = tk.StringVar(value="")

        # ── BODY ──────────────────────────────────────────────────────────────
        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)

        # ── SIDEBAR ───────────────────────────────────────────────────────────
        sidebar = tk.Frame(body, bg=C["sidebar"], width=256)   # 256 so "Compare Environments" fits at 11pt
        sidebar.pack(fill="y", side="left")
        sidebar.pack_propagate(False)
        tk.Frame(sidebar, bg=C["border"], height=1).pack(fill="x", pady=(0, 8))

        # ── SIDEBAR LAYOUT: column of 3 — nav (top, expands), export, report, divider ──
        # Inner column frame so side="left" nav_frame doesn't fight with bottom-pinned buttons
        sidebar_col = tk.Frame(sidebar, bg=C["sidebar"])
        sidebar_col.pack(fill="both", expand=True)

        # Bottom divider + buttons (packed BEFORE nav so they stay pinned at bottom)
        tk.Frame(sidebar_col, bg=C["border"], height=1).pack(fill="x", side="bottom")
        # One "Export & Share" button replaces the five stacked report buttons that used
        # to take ~180px of sidebar height. The menu keeps their original wording.
        self._export_menu_btn = ctk.CTkButton(
            sidebar_col, text="Export & Share  ▴", font=("Segoe UI", cfs(10), "bold"),
            fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
            text_color_disabled="#71717A", corner_radius=6, height=34, cursor="hand2", state="disabled",
            command=lambda: self._popup_menu(self._export_menu, self._export_menu_btn, above=True))
        self._export_menu_btn.pack(fill="x", side="bottom", padx=10, pady=10)
        self._export_menu = self._make_menu()
        self._export_menu.add_command(label="Export Audit Report (CSV / Excel)", command=self._export_csv)
        self._export_menu.add_command(label="View HTML Report", command=self._generate_html_report)
        self._export_menu.add_command(label="Save Report as PDF", command=self._generate_pdf_report)
        self._export_menu.add_command(label="Generate XML Sitemap", command=self._generate_sitemap)
        self._export_menu.add_separator()
        self._export_menu.add_command(label="Share with Client (Zip)", command=self._share_with_client)
        Tooltip(self._export_menu_btn, lambda: TOOLBAR_HELP["export"]
                if str(self._export_menu_btn.cget("state")) == "normal" else TOOLBAR_HELP["export_disabled"])
        tk.Frame(sidebar_col, bg=C["border"], height=1).pack(fill="x", side="bottom")

        # Scrollable area for nav items
        nav_frame = ctk.CTkScrollableFrame(
            sidebar_col,
            fg_color=C["sidebar"],
            bg_color=C["sidebar"],
            scrollbar_button_color="#27272A",
            scrollbar_button_hover_color="#3F3F46",
            corner_radius=0
        )
        nav_frame.pack(fill="both", expand=True)

        # Section groupings: (name, items, collapsible). Labels are keys into _frames,
        # _badge_vars, TAB_COLUMNS and the queries, so display text changes go in NAV_LABELS.
        SIDEBAR_SECTIONS = [
            ("Overview", [("\uE9D9", "Issues Dashboard"), ("\uE7C3", "All Pages"), ("\uE71C", "Issues Only"), ("\uE711", "Errors"), ("\uE7BA", "Warnings"), ("\uE946", "Notices")], False),
            ("Content Audit",  [("\uE8D2", "Meta"), ("\uE7B3", "Headings"), ("\uEB9F", "Images"), ("\uE71B", "Links"), ("\uE8AB", "Internal Links"), ("\uE774", "External Links")], True),
            ("Technical SEO", [("\uE713", "Technical"), ("\uE8B7", "Sitemaps"), ("\uE8C8", "Duplicates"), ("\uE81C", "Server Logs")], True),
            ("Agency Tools", [("\uE930", "Pre-Launch Checklist"), ("\uE81E", "Compare Environments")], True),
        ]

        self._sidebar_btns  = {}
        self._badge_vars    = {}
        self._nav_sections  = {}   # section name -> {"body", "chevron", "collapsible"}
        self._label_section = {}   # view label -> section name
        for section_name, items, collapsible in SIDEBAR_SECTIONS:
            sec = tk.Frame(nav_frame, bg=C["sidebar"])
            sec.pack(fill="x")
            hdr = tk.Frame(sec, bg=C["sidebar"], cursor="hand2" if collapsible else "")
            hdr.pack(fill="x", pady=(12, 2))
            title_lbl = tk.Label(hdr, text=section_name.upper(), font=("Segoe UI", fs(8, small=True), "bold"),
                                 bg=C["sidebar"], fg=C["muted"], anchor="w", padx=18,
                                 cursor="hand2" if collapsible else "")
            title_lbl.pack(side="left", fill="x", expand=True)
            # Body frame holds the items; collapsing forgets only the body, so the
            # header keeps its place and re-packing the body lands right under it.
            # (Named sec_body: `body` is the window's main body frame, used below.)
            sec_body = tk.Frame(sec, bg=C["sidebar"])
            sec_body.pack(fill="x")
            for icon, label in items:
                self._make_sidebar_btn(sec_body, icon, label)
                self._label_section[label] = section_name
            chev = None
            if collapsible:
                chev = tk.Label(hdr, text="▾", font=("Segoe UI", fs(9)), bg=C["sidebar"], fg=C["muted"],
                                cursor="hand2")
                chev.pack(side="right", padx=(0, 16))
                for w in (hdr, title_lbl, chev):
                    w.bind("<Button-1>", lambda e, n=section_name: self._toggle_section(n))
                    w.bind("<Enter>", lambda e, t=title_lbl, c=chev: (t.config(fg=C["text"]), c.config(fg=C["text"])))
                    w.bind("<Leave>", lambda e, t=title_lbl, c=chev: (t.config(fg=C["muted"]), c.config(fg=C["muted"])))
            self._nav_sections[section_name] = {"body": sec_body, "chevron": chev, "collapsible": collapsible}
        # Only Overview starts open, so every section heading fits on a 768px-high
        # screen. Sections the user opens are remembered in settings.json; a section
        # also opens by itself when one of its views is selected (_select_tab).
        try:
            remembered = set(load_settings().get("sidebar_open_sections") or [])
        except Exception:
            remembered = set()
        for section_name, sec in self._nav_sections.items():
            if sec["collapsible"]:
                self._set_section_open(section_name, section_name in remembered)

        self._has_audit = False
        self._update_action_states()

        # ── MAIN CONTENT ──────────────────────────────────────────────────────
        content = tk.Frame(body, bg=C["bg"])
        content.pack(fill="both", expand=True)

        # ── STATS ROW ─────────────────────────────────────────────────────────
        self._stat_vars = {}
        stats_frame = tk.Frame(content, bg=C["bg"])
        stats_frame.pack(fill="x", padx=16, pady=(16, 0))
        kpi_defs = [
            # Each card reads "<number> <unit>" over its label, e.g. "4 pages / WITH ERRORS",
            # so it is clear what is being counted (pages vs images).
            ("Crawled",       "pages",    "\uE909", C["brand"],   C["card2"]),
            ("With errors",   "errors",   "\uE711", C["danger"],  C["card2"]),
            ("With warnings", "warnings", "\uE7BA", C["warning"], C["card2"]),
            ("With notices",  "notices",  "\uE946", C["info"],    C["card2"]),
            ("Broken",        "broken",   "\uEA39", C["danger"],  C["card2"]),
            ("No alt text",   "no_alt",   "\uEB9F", C["warning"], C["card2"]),
        ]
        tab_mapping = {
            "pages": "All Pages", "errors": "Errors", "warnings": "Warnings",
            "notices": "Notices", "broken": "Errors", "no_alt": "Images",
            "sitemaps": "Sitemaps"
        }
        for col, (label, key, icon, color, accent_bg) in enumerate(kpi_defs):
            stats_frame.columnconfigure(col, weight=1)
            outer = tk.Frame(stats_frame, bg=C["bg"])
            outer.grid(row=0, column=col, sticky="nsew", padx=4)
            card_wrap = tk.Frame(outer, bg=C["card"],
                                 highlightthickness=1, highlightbackground=C["border"])
            card_wrap.pack(fill="both", expand=True)
            card_wrap.configure(cursor="hand2")
            icon_lbl = tk.Label(card_wrap, text=icon, font=("Segoe MDL2 Assets", 12),
                     bg=C["card2"], fg=color, cursor="hand2", padx=6, pady=5)
            icon_lbl.pack(side="right", padx=10, pady=10)
            vf = tk.Frame(card_wrap, bg=C["card"], cursor="hand2")
            vf.pack(side="left", pady=10, padx=12)
            var = tk.StringVar(value="0")
            self._stat_vars[key] = var
            num_row = tk.Frame(vf, bg=C["card"], cursor="hand2")
            num_row.pack(anchor="w")
            val_lbl = tk.Label(num_row, textvariable=var, font=("Cascadia Mono", fs(17), "bold"),
                     bg=C["card"], fg=C["text"], cursor="hand2")
            val_lbl.pack(side="left")
            unit_word = STAT_UNITS.get(key, "")
            unit_lbl = tk.Label(num_row, text=unit_word + "s", font=("Segoe UI", fs(10)),
                     bg=C["card"], fg=C["muted"], cursor="hand2")
            unit_lbl.pack(side="left", padx=(6, 0), pady=(6, 0))

            def _sync_unit(*_a, v=var, l=unit_lbl, w=unit_word):
                try:
                    n = int(str(v.get()).replace(",", ""))
                except ValueError:
                    n = 0
                l.configure(text=w if n == 1 else w + "s")
            var.trace_add("write", _sync_unit)
            text_lbl = tk.Label(vf, text=label.upper(), font=("Segoe UI", fs(8, small=True), "bold"),
                     bg=C["card"], fg=C["muted"], cursor="hand2")
            text_lbl.pack(anchor="w")
            all_widgets = (card_wrap, icon_lbl, vf, num_row, val_lbl, unit_lbl, text_lbl)
            for w in all_widgets:
                w.bind("<Button-1>", lambda e, l=tab_mapping[key]: self._select_tab(l))
                w.bind("<Enter>",  lambda e, ws=all_widgets, bg=accent_bg: [x.config(bg=bg) for x in ws])
                w.bind("<Leave>",  lambda e, ws=all_widgets: [x.config(bg=C["card"]) for x in ws])
            Tooltip(list(all_widgets), STAT_HELP.get(key, ""))   # one tip for the whole card

        # ── TABS AREA ─────────────────────────────────────────────────────────
        tabs_container = tk.Frame(content, bg=C["bg"])
        tabs_container.pack(fill="both", expand=True, padx=16, pady=(16, 8))
        self._tabs_container = tabs_container

        # Non-modal warning banner (hidden until a crawl finds noindex pages)
        self._noindex_banner = tk.Frame(content, bg="#3B1212", highlightthickness=1,
                                        highlightbackground="#7F1D1D")
        self._noindex_msg_var = tk.StringVar(value="")
        tk.Label(self._noindex_banner, text="\u26A0", font=("Segoe UI", fs(12), "bold"),
                 bg="#3B1212", fg="#FCA5A5").pack(side="left", padx=(12, 6), pady=8)
        tk.Label(self._noindex_banner, textvariable=self._noindex_msg_var, font=("Segoe UI", fs(10)),
                 bg="#3B1212", fg="#FEE2E2", anchor="w", justify="left").pack(side="left", pady=8)
        ctk.CTkButton(self._noindex_banner, text="Dismiss", width=70, height=26, font=("Segoe UI", cfs(9)),
                      fg_color="#3B1212", hover_color="#5B1A1A", text_color="#FEE2E2",
                      command=self._hide_noindex_banner).pack(side="right", padx=(4, 10))
        ctk.CTkButton(self._noindex_banner, text="Review in Technical SEO", width=170, height=26,
                      font=("Segoe UI", cfs(9), "bold"), fg_color="#991B1B", hover_color="#7F1D1D",
                      text_color="#FEF2F2",
                      command=lambda: (self._hide_noindex_banner(), self._select_tab("Technical"))
                      ).pack(side="right", padx=4)

        tabs_header = tk.Frame(tabs_container, bg=C["bg"])
        tabs_header.pack(fill="x", pady=(0, 6))
        self._tabs_header = tabs_header

        # Left: tab label + row count
        lbl_frame = tk.Frame(tabs_header, bg=C["bg"])
        lbl_frame.pack(side="left")
        self._tab_label_var = tk.StringVar(value="All Pages")
        tk.Label(lbl_frame, textvariable=self._tab_label_var,
                 font=("Segoe UI", fs(12), "bold"), bg=C["bg"], fg=C["text"]).pack(side="left")
        self._row_count_var = tk.StringVar(value="")
        tk.Label(lbl_frame, textvariable=self._row_count_var,
                 font=("Segoe UI", fs(9)), bg=C["bg"], fg=C["muted"]).pack(side="left", padx=(6, 0))
        self._status_counts_var = tk.StringVar(value="")
        self._status_counts_lbl = tk.Label(lbl_frame, textvariable=self._status_counts_var,
                                           font=("Segoe UI", fs(9)), bg=C["bg"], fg=C["muted"])
        self._status_counts_lbl.pack(side="left", padx=(16, 0))

        # Right: filter dropdown + search
        right_frame = tk.Frame(tabs_header, bg=C["bg"])
        right_frame.pack(side="right")

        self.filter_col_var = ctk.StringVar(value="All Columns")
        self.filter_menu = ctk.CTkOptionMenu(
            right_frame, variable=self.filter_col_var,
            values=["All Columns"],
            fg_color=C["card2"], text_color=C["text"], button_color="#24242A",
            button_hover_color="#303036", font=("Segoe UI", cfs(9)),
            width=108, height=30, corner_radius=6,
            command=lambda e: self._apply_search()
        )
        self.filter_menu.pack(side="left", padx=(0, 8))

        self.search_var = tk.StringVar()
        s_entry = ctk.CTkEntry(
            right_frame, textvariable=self.search_var,
            placeholder_text="Filter by URL or title...", placeholder_text_color="#8B8B95",
            font=("Segoe UI", cfs(10)), height=30, width=170,
            fg_color=C["input"], text_color=C["text"],
            border_color=C["border"], border_width=1, corner_radius=6
        )
        s_entry.pack(side="left")
        s_entry.bind("<KeyRelease>", lambda e: self._on_search_key())
        self._attach_hint(s_entry, self.search_var, "Filter by URL or title...")
        
        self.btn_prev = ctk.CTkButton(right_frame, text="<", width=30, height=30, command=self._page_prev, font=("Segoe UI", cfs(12), "bold"), fg_color=C["card2"], hover_color="#24242A")
        self.btn_prev.pack(side="left", padx=(8, 2))
        
        self.page_lbl = tk.Label(right_frame, text="Page 1", bg=C["top_bg"], fg=C["text"], font=("Segoe UI", fs(9)))
        self.page_lbl.pack(side="left", padx=4)
        
        self.btn_next = ctk.CTkButton(right_frame, text=">", width=30, height=30, command=self._page_next, font=("Segoe UI", cfs(12), "bold"), fg_color=C["card2"], hover_color="#24242A")
        self.btn_next.pack(side="left", padx=(2, 16))
        self._header_widgets = [
            (self.filter_menu, dict(side="left", padx=(0, 8))),
            (s_entry, dict(side="left")),
            (self.btn_prev, dict(side="left", padx=(8, 2))),
            (self.page_lbl, dict(side="left", padx=4)),
            (self.btn_next, dict(side="left", padx=(2, 16))),
        ]

        self._header_export = ctk.CTkButton(right_frame, text="Export CSV", font=("Segoe UI", cfs(9), "bold"),
                      fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
                      height=30, width=104, corner_radius=6, cursor="hand2",
                      command=self._export_csv)
        self._header_export.pack(side="left", padx=(8, 0))
        Tooltip(self._header_export, "Export this view, with its current filter and sort. "
                                     "Tick rows first to export only those.")

        container = tk.Frame(tabs_container, bg=C["border"], bd=1)
        container.pack(fill="both", expand=True)
        self._tabs_content_container = container

        self._frames = {}
        self._trees  = {}

        # Issues Dashboard state & cache
        self._issues_data_cache = None
        self._issues_cache_valid = False
        self._issues_cards_rendered = False
        self._issues_fetching = False
        self._issues_token = 0
        all_sidebar_items = [(icon, lbl) for _, items, _collapsible in SIDEBAR_SECTIONS for icon, lbl in items]
        for icon, label in all_sidebar_items:
            f = tk.Frame(container, bg=C["card"])
            self._frames[label] = f
            if label == "Duplicates":
                self._build_dup_frame(f)
            elif label == "Server Logs":
                self._build_server_logs_frame(f)
            elif label == "Issues Dashboard":
                self._build_issues_dashboard_frame(f)
            elif label == "Pre-Launch Checklist":
                self._build_prelaunch_frame(f)
            elif label == "Compare Environments":
                self._build_compare_frame(f)
            else:
                self._trees[label] = self._build_tree_frame(f, TAB_COLUMNS.get(label, []))

        # Empty state overlay — shown until first crawl
        self._empty_frame = tk.Frame(container, bg=C["card"])
        self._empty_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        tk.Label(self._empty_frame, text="SEO", font=("Cascadia Mono", fs(24), "bold"),
                 bg=C["card2"], fg=C["text"], padx=16, pady=12).pack(pady=(60, 14))
        tk.Label(self._empty_frame, text="Ready to audit a website",
                 font=("Segoe UI", fs(18), "bold"), bg=C["card"], fg=C["text"]).pack()
        tk.Label(self._empty_frame,
                 text="Type a site address in the box above, then press Start Full Scan.",
                 font=("Segoe UI", fs(11)), bg=C["card"], fg=C["muted"]).pack(pady=(8, 18))
        steps = tk.Frame(self._empty_frame, bg=C["card"])
        steps.pack()
        for n, (head, body_txt) in enumerate([
            ("Full scan", "Crawls up to the page Limit and Depth you set. Works on localhost and staging sites too."),
            ("Quick scan", "Checks up to 50 pages, 2 clicks deep - good for a fast check before a launch."),
            ("Saved crawls", "Re-open an earlier audit from Audits ▾ > Saved Crawls without crawling again."),
        ], 1):
            row = tk.Frame(steps, bg=C["card"])
            row.pack(anchor="w", pady=4)
            tk.Label(row, text=str(n), font=("Segoe UI", fs(10), "bold"), bg=C["card2"], fg=C["text"],
                     width=3).pack(side="left", padx=(0, 10))
            tk.Label(row, text=head + " - ", font=("Segoe UI", fs(10), "bold"), bg=C["card"],
                     fg=C["text"]).pack(side="left")
            tk.Label(row, text=body_txt, font=("Segoe UI", fs(10)), bg=C["card"],
                     fg=C["muted"]).pack(side="left")

        # ── STATUS BAR ────────────────────────────────────────────────────────
        statusbar = tk.Frame(self, bg=C["sidebar"], height=28)
        statusbar.pack(fill="x", side="bottom")
        statusbar.pack_propagate(False)
        self.status_var = tk.StringVar(value="  Ready.")
        tk.Label(statusbar, textvariable=self.status_var,
                 font=("Segoe UI", fs(8)), bg=C["sidebar"], fg=C["muted"],
                 anchor="w").pack(side="left", fill="x", padx=8)
        tk.Label(statusbar,
                 text=f"Boost It Junior v{__version__}",
                 font=("Segoe UI", fs(8)), bg=C["sidebar"],
                 fg=C["muted"]).pack(side="right", padx=12)
        # Live crawl progress / result summary (single place; previously also in the toolbar)
        self.prog_label = tk.Label(statusbar, text="Ready", font=("Segoe UI", fs(9)), bg=C["sidebar"], fg=C["muted"])
        self.prog_label.pack(side="right", padx=(12, 12))

        self._select_tab("All Pages")

    def _pill_btn(self, parent, text, bg, fg, abg, cmd):
        b = ctk.CTkButton(parent, text=text, font=("Segoe UI", cfs(13), "bold"),
                          fg_color=bg, text_color=fg, hover_color=abg,
                          corner_radius=18, width=110, height=34, cursor="hand2", command=cmd)
        return b

    def _make_sidebar_btn(self, parent, icon, label):
        # Outer wrapper holds accent bar + button content
        outer = tk.Frame(parent, bg=C["sidebar"], cursor="hand2")
        outer.pack(fill="x", padx=0, pady=1)
        # 3px accent bar on left (hidden until active)
        accent_bar = tk.Frame(outer, bg=C["brand"], width=3)
        accent_bar.pack(side="left", fill="y")
        accent_bar.pack_forget()  # hidden initially
        frame = tk.Frame(outer, bg=C["sidebar"], cursor="hand2")
        frame.pack(side="left", fill="x", expand=True, padx=(8, 4))
        icon_lbl = tk.Label(frame, text=icon, font=("Segoe MDL2 Assets", 11),
                            bg=C["sidebar"], fg=C["muted"], width=3)
        icon_lbl.pack(side="left", padx=(4, 4), pady=7)
        name_lbl = tk.Label(frame, text=NAV_LABELS.get(label, label), font=("Segoe UI", fs(11)),
                            bg=C["sidebar"], fg=C["text"], anchor="w")
        name_lbl.pack(side="left", fill="x", expand=True)
        # Badge with urgency colors
        badge_var = tk.StringVar(value="")
        self._badge_vars[label] = badge_var
        badge_bg = C["card2"]
        badge_fg = C["text"]
        badge_lbl = tk.Label(outer, textvariable=badge_var,
                             font=("Segoe UI", fs(8, small=True), "bold"),
                             bg=badge_bg, fg=badge_fg, padx=5, pady=1)

        def _toggle_badge(*_a, v=badge_var, l=badge_lbl):
            try:
                if v.get():
                    if not l.winfo_manager():
                        l.pack(side="right", padx=(0, 10))
                elif l.winfo_manager():
                    l.pack_forget()
            except Exception:
                pass
        badge_var.trace_add("write", _toggle_badge)
        self._sidebar_btns[label] = (outer, frame, icon_lbl, name_lbl, accent_bar)
        for w in (outer, frame, icon_lbl, name_lbl):
            w.bind("<Button-1>", lambda e, l=label: self._select_tab(l))
        outer.bind("<Enter>",
            lambda e, o=outer, f=frame, i=icon_lbl, n=name_lbl: [
                w.config(bg=C["sidebar2"]) for w in (o, f, i, n)])
        outer.bind("<Leave>",
            lambda e, l=label, o=outer, f=frame, i=icon_lbl, n=name_lbl:
                self._sb_restore(l, o, f, i, n))
        # Bound after the hover-colour handlers above (which replace bindings); add="+" keeps both.
        _help = NAV_HELP.get(label, "")
        if NAV_BADGE_HELP.get(label):
            _help += f"\n\nThe number shows {NAV_BADGE_HELP[label]}."
        Tooltip([outer, frame, icon_lbl, name_lbl, badge_lbl], _help)

    # ── Sidebar sections ───────────────────────────────────────────────────────
    def _set_section_open(self, name, is_open):
        sec = getattr(self, "_nav_sections", {}).get(name)
        if not sec or not sec["collapsible"]:
            return
        body = sec["body"]
        if is_open and not body.winfo_manager():
            body.pack(fill="x")
        elif not is_open and body.winfo_manager():
            body.pack_forget()
        sec["chevron"].configure(text="▾" if is_open else "▸")

    def _toggle_section(self, name):
        sec = self._nav_sections.get(name)
        if not sec:
            return
        self._set_section_open(name, not sec["body"].winfo_manager())
        # Remember the user's choice for next launch.
        try:
            settings = load_settings()
            settings["sidebar_open_sections"] = [
                n for n, s_ in self._nav_sections.items()
                if s_["collapsible"] and s_["body"].winfo_manager()]
            save_settings(settings)
        except Exception:
            pass

    # ── Toolbar / export menus ─────────────────────────────────────────────────
    def _make_menu(self):
        return tk.Menu(self, tearoff=0, bg="#18181C", fg="#FAFAFA",
                       activebackground="#3F3F46", activeforeground="#FFFFFF",
                       disabledforeground="#71717A", font=("Segoe UI", fs(10)))

    def _popup_menu(self, menu, anchor, above=False, align_right=False):
        """Open `menu` under (or above) the button that owns it."""
        try:
            self.update_idletasks()
            x = anchor.winfo_rootx()
            if align_right:  # keep a menu on the far right of the toolbar on screen
                x = anchor.winfo_rootx() + anchor.winfo_width() - menu.winfo_reqwidth()
            y = (anchor.winfo_rooty() - menu.winfo_reqheight()) if above \
                else (anchor.winfo_rooty() + anchor.winfo_height())
            menu.tk_popup(x, y)
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass

    def _confirm_clear_audit(self):
        # The confirmation lives here, not in _clear_audit, so code and tests that
        # clear programmatically are never blocked by a dialog.
        if messagebox.askyesno("Clear audit?",
                               "This removes the current crawl results from the app.\n\n"
                               "Audits you saved with \"Save This Audit\" are not affected.\n\n"
                               "Clear the current audit?", icon="warning"):
            self._clear_audit()

    def _update_action_states(self):
        """The single place that decides which actions are available.

        Driven by two facts: is a crawl running (_is_crawl) and is there a finished or
        loaded audit to act on (_has_audit).
        """
        if not hasattr(self, "_audit_menu") or not hasattr(self, "_export_menu"):
            return
        running = bool(getattr(self, "_is_crawl", False))
        has_audit = bool(getattr(self, "_has_audit", False)) and not running

        if running:
            if self._idle_controls.winfo_manager():
                self._idle_controls.pack_forget()
            if not self._running_controls.winfo_manager():
                self._running_controls.pack(side="left")
        else:
            if self._running_controls.winfo_manager():
                self._running_controls.pack_forget()
            if not self._idle_controls.winfo_manager():
                self._idle_controls.pack(side="left")
        idle_state = "disabled" if running else "normal"
        self.start_btn.configure(state=idle_state)
        self.quick_scan_btn.configure(state=idle_state)

        audit_state = "normal" if has_audit else "disabled"
        self._audit_menu.entryconfigure(self._audit_menu_idx["load"], state=idle_state)
        self._audit_menu.entryconfigure(self._audit_menu_idx["save"], state=audit_state)
        self._audit_menu.entryconfigure(self._audit_menu_idx["clear"], state=audit_state)
        self._audit_menu_btn.configure(state=idle_state)
        for i in range(self._export_menu.index("end") + 1):
            if self._export_menu.type(i) != "separator":
                self._export_menu.entryconfigure(i, state=audit_state)
        self._export_menu_btn.configure(state=audit_state)

    # Called by the database-error path in _start_crawl (was referenced but never defined).
    _update_start_button_state = _update_action_states

    def _sb_restore(self, label, outer, frame, icon_lbl, name_lbl):
        is_active = label == self._active
        bg = "#27272A" if is_active else C["sidebar"]
        fg = C["text"]
        for w in (outer, frame, icon_lbl, name_lbl): w.config(bg=bg)
        name_lbl.config(fg=fg)

    def _on_search_key(self, event=None):
        if self._search_timer:
            self.after_cancel(self._search_timer)
        self._search_timer = self.after(250, self._apply_search)


    def _page_prev(self):
        self._offset = max(0, getattr(self, "_offset", 0) - 1000)
        self.page_lbl.configure(text=f"Page {self._offset // 1000 + 1}")
        self._apply_search()

    def _page_next(self):
        self._offset = getattr(self, "_offset", 0) + 1000
        self.page_lbl.configure(text=f"Page {self._offset // 1000 + 1}")
        self._apply_search()

    def _select_tab(self, label):
        self._drain_ui_events()
        self._active = label
        self._tab_label_var.set(label)
        self.search_var.set("")
        self._offset = 0
        if hasattr(self, "page_lbl"): self.page_lbl.configure(text="Page 1")
        cols = TAB_COLUMNS.get(label, [])
        self.filter_menu.configure(values=["All Columns"] + [c[0] for c in cols])
        self.filter_col_var.set("All Columns")
        self._sort_col = cols[0][1] if cols else "url"
        self._sort_rev = False
        for lbl, (outer, frame, icon_lbl, name_lbl, accent_bar) in self._sidebar_btns.items():
            is_active = lbl == label
            bg = "#27272A" if is_active else C["sidebar"]
            fg = C["text"]
            icon_fg = C["text"] if is_active else C["muted"]
            for w in (outer, frame, icon_lbl, name_lbl): w.config(bg=bg)
            name_lbl.config(fg=fg)
            icon_lbl.config(fg=icon_fg)
            if is_active:
                accent_bar.pack(side="left", fill="y")
            else:
                accent_bar.pack_forget()
        # Stat cards and the noindex banner jump straight to views like Technical SEO;
        # make sure the selected item is visible even if its section was collapsed.
        self._set_section_open(getattr(self, "_label_section", {}).get(label), True)
        for lbl, f in self._frames.items(): f.place_forget()
        self._frames[label].place(relx=0, rely=0, relwidth=1, relheight=1)
        self._sync_empty_state()

        # Header filter/search/pager only apply to table tabs (Server Logs has its own toolbar)
        if hasattr(self, "_header_widgets"):
            for w, _kw in self._header_widgets:
                w.pack_forget()
            self._header_export.pack_forget()
            if label not in ("Server Logs", "Duplicates"):
                for w, kw in self._header_widgets:
                    w.pack(**kw)
            if label != "Server Logs":
                self._header_export.pack(side="left", padx=(8, 0))

        # Status-code summary only makes sense for page-level tabs; clear stale row counts elsewhere
        _page_tabs = ("All Pages", "Issues Only", "Errors", "Warnings", "Notices", "Meta", "Headings", "Links", "Technical")
        lbl = getattr(self, "_status_counts_lbl", None)
        if lbl is not None:
            if label in _page_tabs:
                if not lbl.winfo_manager():
                    lbl.pack(side="left", padx=(16, 0))
            elif lbl.winfo_manager():
                lbl.pack_forget()
        if label not in _page_tabs + ("Images", "Internal Links"):
            self._row_count_var.set("")

        # Toggle table header visibility: hide for Issues Dashboard to show clean view
        if hasattr(self, "_tabs_header") and hasattr(self, "_tabs_content_container"):
            if label in ("Issues Dashboard", "Pre-Launch Checklist", "Compare Environments"):
                if self._tabs_header.winfo_manager():
                    self._tabs_header.pack_forget()
            else:
                if not self._tabs_header.winfo_manager():
                    self._tabs_header.pack(fill="x", pady=(0, 6), before=self._tabs_content_container)

        if label == "Server Logs":
            self._refresh_log_subview()
        elif label == "Duplicates":
            self._update_dup_panel()
        elif label == "Issues Dashboard":
            self._update_issues_dashboard()
        elif label == "Pre-Launch Checklist":
            self._refresh_prelaunch_checklist()
        else:
            self._apply_search()

    def _attach_hint(self, entry, var, text):
        """Show `text` inside `entry` while `var` is empty (CTkEntry placeholders do not work with textvariable)."""
        try:
            bg = entry.cget("fg_color")
            lbl = tk.Label(entry, text=text, font=("Segoe UI", fs(9)), bg=bg, fg="#8B8B95", cursor="xterm")
            lbl.place(x=10, rely=0.5, anchor="w")
            lbl.bind("<Button-1>", lambda e: entry.focus_set())

            def _sync(*_a):
                try:
                    if var.get():
                        lbl.place_forget()
                    else:
                        lbl.place(x=10, rely=0.5, anchor="w")
                except Exception:
                    pass
            var.trace_add("write", _sync)
            _sync()
        except Exception:
            pass

    def _sync_empty_state(self):
        """Show the 'Ready to audit' overlay until the first audit exists (or is loaded)."""
        frame = getattr(self, "_empty_frame", None)
        if frame is None:
            return
        has_audit = (
            self.stat_pages > 0
            or getattr(self, "_is_crawl", False)
            or getattr(self, "_audit_loaded", False)
        )
        if has_audit:
            frame.place_forget()
        else:
            frame.lift()
            frame.place(relx=0, rely=0, relwidth=1, relheight=1)

    def _build_tree_frame(self, parent, columns):
        col_ids = [c[1] for c in columns]
        tree = ttk.Treeview(parent, columns=col_ids, show="tree headings",
                            style="T.Treeview", selectmode="browse")
        vsb = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        tree.pack(fill="both",  expand=True)
        
        tree.heading("#0", text="☐")
        tree.column("#0", width=40, stretch=False, anchor="center")

        # Row state tags
        tree.tag_configure("err",  background=C["row_err"],  foreground=C["text"])
        tree.tag_configure("warn", background=C["row_warn"], foreground=C["text"])
        tree.tag_configure("info", background=C["row_info"], foreground=C["text"])
        tree.tag_configure("ok",   background=C["card"],     foreground=C["text"])
        tree.tag_configure("alt",  background=C["row_alt"],  foreground=C["text"])
        # Hover highlight
        tree.tag_configure("hover", background="#202024", foreground=C["text"])
        self._hovered_iid = None
        self._hovered_tags = None

        def _on_motion(event):
            item = tree.identify_row(event.y)
            if self._hovered_iid and self._hovered_iid != item:
                if tree.exists(self._hovered_iid) and self._hovered_tags is not None:
                    tree.item(self._hovered_iid, tags=self._hovered_tags)
                self._hovered_iid = None
                self._hovered_tags = None
            if item and item != self._hovered_iid:
                current_tags = tree.item(item, "tags")
                if "hover" not in current_tags:
                    self._hovered_iid = item
                    self._hovered_tags = current_tags
                    tree.item(item, tags=(current_tags[0], "hover") if current_tags else ("hover",))

        def _on_leave(event):
            if self._hovered_iid and tree.exists(self._hovered_iid) and self._hovered_tags is not None:
                tree.item(self._hovered_iid, tags=self._hovered_tags)
            self._hovered_iid = None
            self._hovered_tags = None
            
        def _on_click(event):
            region = tree.identify_region(event.x, event.y)
            if region == "cell" or region == "tree":
                col = tree.identify_column(event.x)
                if col == '#0':
                    iid = tree.identify_row(event.y)
                    if iid:
                        current = tree.item(iid, "text")
                        new_val = "☑" if current == "☐" else "☐"
                        tree.item(iid, text=new_val)
            elif region == "heading":
                col = tree.identify_column(event.x)
                if col == '#0':
                    # toggle all
                    current_header = tree.heading("#0", "text")
                    new_header = "☑" if current_header == "☐" else "☐"
                    tree.heading("#0", text=new_header)
                    for child in tree.get_children():
                        tree.item(child, text=new_header)

        tree.bind("<Motion>", _on_motion)
        tree.bind("<Leave>",  _on_leave)
        tree.bind("<Button-1>", _on_click)
        # Column widths were designed for 10pt table text; scale them with the font size.
        width_scale = fs(11) / 10
        for label, col_id, width, anchor in columns:
            tree.heading(col_id, text=label,
                         command=lambda c=col_id, t=tree: self._sort_tree(t, c))
            tree.column(col_id, width=round(width * width_scale), anchor=anchor,
                        stretch=False, minwidth=40)
        # After the <Motion>/<Leave> binds above: those replace earlier bindings,
        # while HeadingTooltip adds its own with add="+".
        HeadingTooltip(tree, COLUMN_HELP)
        tree.bind("<Double-1>", lambda e, t=tree: self._open_detail(t, e))
        tree.bind("<Return>",   lambda e, t=tree: self._open_detail(t))
        tree.bind("<Button-3>", lambda e, t=tree: self._show_context_menu(e, t))
        return tree

    def _build_query(self, tab: str, ignore_search: bool = False):
        """Return (sql, args) for a table tab using the current search/filter/sort state."""
        from boost_it.repositories.page_repository import PageRepository
        repo = PageRepository(self.db_engine)
        q = "" if ignore_search else self.search_var.get().strip().lower()
        return repo.get_tab_query(
            tab, q, self.filter_col_var.get(), self._sort_col, self._sort_rev,
            TAB_COLUMNS.get(tab, []), ignore_search=ignore_search,
        )

    def _build_log_subview_query(self, sub_name: str, ignore_limit: bool = False):
        """Return (sql, args) for a server-log sub-view using the current sort/search state."""
        repo = LogRepository(self.db_engine)
        return repo.get_log_subview_query(
            sub_name, self.log_search_var.get().strip().lower(), self._sort_col, self._sort_rev,
            self._log_sub_cols.get(sub_name, []), 1000, getattr(self, "_offset", 0),
            ignore_limit=ignore_limit,
        )

    def _export_csv(self, target_filepath: str = None):
        tab = self._active
        tree = None
        if tab == "Server Logs":
            sub_name = self.log_subview_var.get()
            tree = self._log_sub_trees.get(sub_name)
        elif tab != "Duplicates" and tab != "Issues Dashboard":
            tree = self._trees.get(tab)
            
        if tree and not target_filepath:
            checked_iids = [child for child in tree.get_children() if tree.item(child, "text") == "☑"]
            if checked_iids:
                import tkinter as tk
                menu = tk.Menu(self, tearoff=0, bg="#27272A", fg="#FAFAFA",
                               activebackground="#3F3F46", activeforeground="#FFFFFF",
                               font=("Segoe UI", fs(9)))
                menu.add_command(label=f"Export Selected ({len(checked_iids)})", command=lambda: self._export_checked_rows(tree, checked_iids))
                menu.add_command(label="Export All", command=lambda: self._export_csv_internal(target_filepath))
                menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
                return
                
        self._export_csv_internal(target_filepath)

    def _export_csv_internal(self, target_filepath: str = None):
        if not self.db_engine:
            if not target_filepath:
                messagebox.showinfo("Export", "Nothing to export yet.")
            return

        tab = self._active
        
        # Duplicates tab is a Text widget, not a Treeview
        if tab == "Duplicates":
            if target_filepath:
                fp = target_filepath
            else:
                suggested = "Duplicates_Report"
                fp = filedialog.asksaveasfilename(
                    defaultextension=".txt",
                    filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
                    initialfile=f"{suggested}.txt",
                    title="Export Duplicates Report"
                )
            if not fp: return
            try:
                content = self._dup_text.get("1.0", "end-1c")
                with open(fp, 'w', encoding='utf-8') as f:
                    f.write(content)
                if not target_filepath:
                    messagebox.showinfo("Success", "Exported duplicates report successfully.")
            except PermissionError as pe:
                if not target_filepath:
                    messagebox.showerror("File In Use", f"Cannot write to '{fp}' because it is open in another program.\n\nPlease close the file and try again.")
                else:
                    raise
            except Exception as e:
                if not target_filepath:
                    messagebox.showerror("Export Error", "An unexpected error occurred while exporting the file. Please ensure you have write permissions.")
                else:
                    raise
            return
            
        if tab == "Server Logs":
            sub_name = self.log_subview_var.get()
            tree = self._log_sub_trees.get(sub_name)
            if not tree or not self.db_engine:
                if not target_filepath:
                    messagebox.showinfo("Export", f"Nothing to export in '{sub_name}'.")
                return

            if target_filepath:
                fp = target_filepath
            else:
                suggested = sub_name.replace(" ", "_")
                fp = filedialog.asksaveasfilename(
                    defaultextension=".csv",
                    filetypes=[("CSV files", "*.csv"), ("Excel files", "*.xlsx"), ("All files", "*.*")],
                    initialfile=f"{suggested}.csv",
                    title=f"Export {sub_name}"
                )
            if not fp: return

            try:
                if fp.lower().endswith(".xlsx"):
                    export_to_excel(self.db_engine.db_path, fp)
                else:
                    q = self.log_search_var.get().strip().lower()
                    sort_col = self._sort_col
                    sort_rev = self._sort_rev
                    cols = self._log_sub_cols.get(sub_name, [])
                    from boost_it.repositories.log_repository import LogRepository
                    repo = LogRepository(self.db_engine)
                    # Use a large limit for export
                    rows_dicts = repo.fetch_logs_for_subview(sub_name, q, sort_col, sort_rev, cols, 1000000, 0)

                    headers = [c[0] for c in cols]
                    rows = []
                    for r in rows_dicts:
                        vals = tuple(_fmt(r.get(c[1], "")) for c in cols)
                        rows.append(vals)
                    export_records_to_csv(fp, headers, rows)

                if not target_filepath:
                    messagebox.showinfo("Success", f"Exported '{sub_name}' successfully.")
            except PermissionError as pe:
                if not target_filepath:
                    messagebox.showerror("File In Use", f"Cannot write to '{fp}' because it is open in another program.\n\nPlease close the file and try again.")
                else:
                    raise
            except Exception as e:
                if not target_filepath:
                    messagebox.showerror("Export Error", "An unexpected error occurred while exporting the file. Please ensure you have write permissions.")
                else:
                    raise
            return

        tree = self._trees.get(tab)
        if not tree:
            if not target_filepath:
                messagebox.showinfo("Export", f"Nothing to export in '{tab}' section.")
            return

        if target_filepath:
            fp = target_filepath
        else:
            suggested = tab.replace(" ", "_")
            fp = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV files", "*.csv"), ("Excel files", "*.xlsx"), ("All files", "*.*")],
                initialfile=f"{suggested}.csv",
                title=f"Export {tab}"
            )
        if not fp: return
        
        # Tkinter is not thread-safe: read every widget value here, not in the worker thread
        _q = self.search_var.get().strip().lower()
        _f_col = self.filter_col_var.get()
        _sort_col = self._sort_col
        _sort_rev = self._sort_rev
        _tab_columns = TAB_COLUMNS.get(tab, [])
        _headers = [
            str(tree.heading(col)["text"]).replace(" ▲", "").replace(" ▼", "")
            for col in tree["columns"]
        ]

        def _do_export():
            try:
                from boost_it.repositories.page_repository import PageRepository
                repo = PageRepository(self.db_engine)
                rows_dicts = repo.fetch_pages_for_tab(
                    tab, _q, _f_col, _sort_col, _sort_rev, _tab_columns, 1000000, 0)
                rows = [tuple(_fmt(r.get(c[1], "")) for c in _tab_columns) for r in rows_dicts]

                if fp.lower().endswith(".xlsx"):
                    # Excel must reflect the tab/filter/sort the user is looking
                    # at, exactly like CSV does.
                    export_records_to_excel(fp, _headers, rows, sheet_title=tab)
                else:
                    export_records_to_csv(fp, _headers, rows)

                if not target_filepath:
                    self.after(0, lambda: messagebox.showinfo("Success", f"Exported '{tab}' successfully (all rows)."))
            except PermissionError:
                if not target_filepath:
                    self.after(0, lambda: messagebox.showerror("File In Use", f"Cannot write to '{fp}' because it is open in another program.\n\nPlease close the file and try again."))
                else:
                    raise
            except Exception as e:
                _err = str(e)
                if not target_filepath:
                    self.after(0, lambda: messagebox.showerror("Export Error", f"An unexpected error occurred while exporting the {tab} report. Please ensure you have write permissions."))
                else:
                    raise
            finally:
                if hasattr(self, "status_var"):
                    self.after(0, lambda: self.status_var.set("Ready"))

        if hasattr(self, "status_var"):
            self.status_var.set(f"Exporting {tab}…")
        if target_filepath:
            # Programmatic export (explicit path): run inline so callers can use the file at once
            _do_export()
        else:
            threading.Thread(target=_do_export, daemon=True).start()

    def _export_dashboard_section(self, section_name, is_severity=False):
        if not self.db_engine: return
        
        import re
        if is_severity:
            suggested = f"All_{section_name}"
        else:
            suggested = re.sub(r'^\[.*?\]\s*', '', section_name)
        suggested = re.sub(r'[\\/*?:"<>|]', '', suggested).strip()
        
        fp = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"{suggested}.csv",
            title=f"Export {section_name}"
        )
        if not fp: return
        try:
            from boost_it.repositories.page_repository import PageRepository
            repo = PageRepository(self.db_engine)
            if is_severity:
                rows_data = repo.get_pages_by_issue(f"[{section_name}]")
            else:
                rows_data = repo.get_pages_by_issue(section_name)

            cols = TAB_COLUMNS.get("All Pages", [])
            headers = [c[0] for c in cols]
            rows = []
            for r in rows_data:
                vals = tuple(_fmt(r.get(c[1], "")) for c in cols)
                rows.append(vals)
            
            export_records_to_csv(fp, headers, rows)
            messagebox.showinfo("Success", f"Exported '{section_name}' successfully.")
        except Exception as e:
            messagebox.showerror("Export Error", "An unexpected error occurred while exporting the file. Please ensure you have write permissions.")

    def _export_issues_dashboard_tree(self):
        tree = getattr(self, "_issues_dashboard_tree", None)
        if not tree: return
        title = self._issues_table_title_var.get().replace("Affected URLs: ", "")
        if "Click an issue" in title or "Select an issue" in title or "No audit loaded" in title:
            messagebox.showinfo("Info", "Select an issue first.")
            return
            
        import re
        suggested = re.sub(r'^\[.*?\]\s*', '', title)
        suggested = re.sub(r'[\\/*?:"<>|]', '', suggested).strip()
        
        fp = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"{suggested}.csv",
            title=f"Export {title}"
        )
        if not fp: return
        
        cols = TAB_COLUMNS.get("Issues Only", [])
        headers = [c[0] for c in cols]
        rows = []
        for child in tree.get_children():
            # Skip the first value (checkbox state) if you want, but values returns what was inserted.
            rows.append(tree.item(child)["values"])
            
        try:
            export_records_to_csv(fp, headers, rows)
            messagebox.showinfo("Success", f"Exported {_plural(len(rows), 'URL')} successfully.")
        except Exception as e:
            messagebox.showerror("Export Error", "An unexpected error occurred while exporting the file. Please ensure you have write permissions.")

    def _run_on_ui_thread(self, func, *args, **kwargs):
        """Safely execute a callback on the main Tkinter thread."""
        self.ui_queue.put({"type": "CALLBACK", "func": func, "args": args, "kwargs": kwargs})
        try:
            self.after(0, self._drain_ui_events)
        except Exception:
            pass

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
                
            if event.get("type") == "CALLBACK":
                try:
                    event["func"](*event.get("args", ()), **event.get("kwargs", {}))
                except Exception as e:
                    print("Error executing queued UI callback:", e)
                count += 1
                continue
                
            if event.get("type") == "ERROR":
                from tkinter import messagebox
                messagebox.showerror("Crawl Error", event.get("msg", "Unknown Error"))
                self.status_var.set(event.get("msg", "Error"))
                count += 1
                continue
                
            if event.get("type") == "STATUS":
                self.status_var.set(event.get("msg", ""))
                count += 1
                continue

            if event.get("type") == "PAGE_AUDITED":
                self.stat_pages += 1
                if event.get("status_code", 0) >= 400 or event.get("status_code", 0) == 0:
                    self.stat_broken += 1
                self.stat_no_alt += event.get("images_without_alt", 0)
                if "[Error]" in event.get("issues", ""): self.stat_errors += 1
                if "[Warning]" in event.get("issues", ""): self.stat_warnings += 1
                if "[Notice]" in event.get("issues", ""): self.stat_notices += 1

                self.badge_counts["All Pages"] += 1
                if event.get("issue_count", 0) > 0: self.badge_counts["Issues Only"] += 1
                if "[Error]" in event.get("issues", ""): self.badge_counts.setdefault("Errors", 0); self.badge_counts["Errors"] += 1
                if "[Warning]" in event.get("issues", ""): self.badge_counts.setdefault("Warnings", 0); self.badge_counts["Warnings"] += 1
                if "[Notice]" in event.get("issues", ""): self.badge_counts.setdefault("Notices", 0); self.badge_counts["Notices"] += 1
                if event.get("title_issue") or event.get("meta_description_issue"): self.badge_counts["Meta"] += 1
                if event.get("heading_issue"): self.badge_counts["Headings"] += 1
                if event.get("images_without_alt", 0) > 0: self.badge_counts["Images"] += 1
                if event.get("redirect_url"): self.badge_counts["Links"] += 1
                if not event.get("is_indexable"): self.badge_counts["Technical"] += 1

                crawled = event["crawled"]
                queued = event.get("queued", 0) or 0
                # Progress as "share of discovered work done". Measuring against
                # max_pages left the bar stuck at 20% on a 40-page site crawled
                # with the default 200-page cap.
                pct = min(99.0, crawled / max(crawled + queued, 1) * 100.0)
                self.progress_bar.set(pct / 100.0)
                self.prog_pct_var.set(f"{pct:.0f}%")
                self.prog_label.config(
                    text=f"Crawled {crawled}  ·  Queued {queued}  ·  {self.stat_errors:,} with errors")
                updates = True
            count += 1
            
        if updates:
            self._stat_vars["pages"].set(str(self.stat_pages))
            self._stat_vars["errors"].set(str(self.stat_errors))
            self._stat_vars["warnings"].set(str(self.stat_warnings))
            self._stat_vars["notices"].set(str(self.stat_notices))
            self._stat_vars["broken"].set(str(self.stat_broken))
            self._stat_vars["no_alt"].set(str(self.stat_no_alt))
            
            for label, var in self._badge_vars.items():
                n = self.badge_counts.get(label, 0)
                # Internal links logic requires full DB query in actual app to be accurate on a per-link basis, 
                if n > 0:
                    val = str(n)
                elif self.stat_pages > 0 and label in ("Errors", "Warnings", "Notices", "Issues Only", "All Pages"):
                    val = "0"
                else:
                    val = ""
                var.set(val)



    def _open_settings(self):
        SettingsDialog(self)

    def _start_crawl(self):


        url = _with_scheme(self.url_var.get())
        if not re.match(r"^https?://", url, re.IGNORECASE):
            self._abort_quick_scan()
            messagebox.showerror("Error", "Please enter a valid website address.")
            return
        # Show the address actually being crawled, so an added http:// or https:// is visible.
        if url != self.url_var.get():
            self.url_var.set(url)

        self._is_crawl = True
        self._is_paused = False
        self._hide_noindex_banner()
        
        self._issues_data_cache = None
        self._issues_cache_valid = False
        self._issues_cards_rendered = False
        self._issues_token += 1
        self._issues_fetching = False

        if self.db_engine is not None:
            try:
                self.db_engine.stop_and_flush()
            except Exception:
                pass

        if hasattr(self, "_empty_frame"):
            self._empty_frame.place_forget()
            self.db_engine = None

        try:
            self.db_engine = DuckDBStorageEngine(os.path.join(os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior'), "audit_session.duckdb"), reset=True)
        except Exception as _db_exc:
            _msg = str(_db_exc)
            if "lock" in _msg.lower() or "already" in _msg.lower() or "file" in _msg.lower():
                messagebox.showerror(
                    "Database Locked",
                    "Another instance of Boost It Junior is already open.\n\n"
                    "Please close the other window before starting a new audit.",
                )
            else:
                messagebox.showerror("Database Error", "Could not initialize the local database file. Please ensure you have enough disk space and write permissions.")
            self.db_engine = None
            # Nothing started: undo the "crawling" state set above.
            self._is_crawl = False
            self._has_audit = False
            self._abort_quick_scan()
            self._update_start_button_state()
            return
        while not self.ui_queue.empty():
            try:
                self.ui_queue.get_nowait()
            except queue.Empty:
                break
        self.stat_pages = 0
        self.stat_errors = 0
        self.stat_warnings = 0
        self.stat_notices = 0
        self.stat_broken = 0
        
        
        self.stat_no_alt = 0
        self.badge_counts = {k: 0 for k in self.badge_counts}
        
        for tree in self._trees.values(): tree.delete(*tree.get_children())
        self.pause_btn.configure(text="Pause", state="normal", fg_color=C["card2"], text_color=C["text"])
        self.stop_btn.configure(text="Stop", state="normal", fg_color=C["brand"], text_color="#111114",
                                hover_color=C["brand2"])
        self._has_audit = False
        self._update_action_states()   # shows Pause / Stop, disables the menus
        # Clear health score badge
        self._set_score_display()
        self._site_unreachable = False
        self._result_prefix = None
        # Update topbar domain pill
        from urllib.parse import urlparse
        _host = urlparse(url).netloc or url.replace("https://", "").replace("http://", "").split("/")[0]
        self._topbar_domain_var.set(f"  {_host}  ▸")
        self._topbar_domain_btn.configure(text_color=C["text"])
        self._topbar_pages_var.set("Crawling…")
        self.progress_var.set(0)
        self.prog_pct_var.set("0%")
        self.prog_label.config(text="Initialising crawl…", fg=C["muted"])
        self.status_var.set("  Crawling…")
        try:    mp = int(self.max_pages_var.get())
        except ValueError: mp = 200
        try:    md = int(self.max_depth_var.get())
        except ValueError: md = 5
        settings = load_settings()
        # Image byte-size measurement is opt-in: it costs one blocking HEAD per
        # image and was the single biggest drag on crawl throughput.
        try:
            import auditor as _auditor_mod
            _auditor_mod.FETCH_IMAGE_SIZES = bool(settings.get("fetch_image_sizes", False))
        except Exception:
            pass
        self._crawl_thread = threading.Thread(
            target=crawl,
            args=(url, mp, md, self.robots_var.get(), settings["concurrency"], self.db_engine, self.ui_queue, self._on_done, settings),
            daemon=True
        )
        self._crawl_thread.start()
        self._start_live_table()   # fill the open table while the crawl runs

    def _save_audit(self):
        if not self.db_engine:
            return
        
        # We must CLOSE the DuckDB connection to release the file lock on Windows before copying.
        db_path = self.db_engine.db_path
        self.db_engine.close()

        saved_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'SavedAudits')
        os.makedirs(saved_dir, exist_ok=True)
        
        from urllib.parse import urlparse
        import datetime
        url = _with_scheme(self.url_var.get())
        host = urlparse(url).netloc or "unknown"
        
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{_safe_filename(host)}_{timestamp}.seospider"
        filepath = os.path.join(saved_dir, filename)

        try:
            import shutil
            shutil.copy2(db_path, filepath)
            
            # Re-open the connection so the UI continues working
            from boost_it.repositories.database import DuckDBStorageEngine
            self.db_engine = DuckDBStorageEngine(db_path, reset=False)
            
            self.status_var.set(f"  Audit saved to {filename}")
            from tkinter import messagebox
            messagebox.showinfo("Saved", f"Audit saved successfully:\n{filename}")
        except Exception as e:
            # Try to reopen even if it failed
            from boost_it.repositories.database import DuckDBStorageEngine
            self.db_engine = DuckDBStorageEngine(db_path, reset=False)
            
            self.status_var.set(f"  Error saving audit: {e}")
            from tkinter import messagebox
            messagebox.showerror("Error", f"Failed to save audit:\n{e}")

    def _show_saved_crawls(self):
        saved_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'SavedAudits')
        os.makedirs(saved_dir, exist_ok=True)
        
        import customtkinter as ctk
        import tkinter as tk
        popup = ctk.CTkToplevel(self)
        popup.title("Saved Crawls")
        popup.geometry("600x400")
        
        # Determine theme colors from our globals C mapping if possible
        try:
            bg_col = C["bg"]
            sb_col = C["sidebar"]
            c2_col = C["card2"]
            cd_col = C["card"]
            txt_col = C["text"]
            mut_col = C["muted"]
            brand_col = C["brand"]
            brand2_col = C["brand2"]
            danger_col = C["danger"]
        except:
            bg_col = "#09090B"
            sb_col = "#18181B"
            c2_col = "#27272A"
            cd_col = "#18181B"
            txt_col = "#FAFAFA"
            mut_col = "#A1A1AA"
            brand_col = "#3B82F6"
            brand2_col = "#2563EB"
            danger_col = "#EF4444"
            
        popup.configure(fg_color=bg_col)
        popup.grab_set()
        popup.bind("<Escape>", lambda e: popup.destroy())
        
        hdr = tk.Frame(popup, bg=sb_col, height=58)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="Saved Crawls", font=("Segoe UI", fs(13), "bold"), bg=sb_col, fg=txt_col).pack(side="left", padx=20, pady=14)
        tk.Button(hdr, text="✕  Close", font=("Segoe UI", fs(9)),
                  bg=sb_col, fg=mut_col,
                  activebackground=c2_col, activeforeground=txt_col,
                  relief="flat", cursor="hand2", bd=0,
                  command=popup.destroy).pack(side="right", padx=16)
        
        list_frame = ctk.CTkScrollableFrame(popup, fg_color=cd_col, corner_radius=8)
        list_frame.pack(fill="both", expand=True, padx=16, pady=16)

        def refresh_list():
            for w in list_frame.winfo_children():
                w.destroy()
            
            files = [f for f in os.listdir(saved_dir) if f.endswith(".seospider")]
            files.sort(key=lambda x: os.path.getmtime(os.path.join(saved_dir, x)), reverse=True)
            
            if not files:
                tk.Label(list_frame, text="No saved crawls found.", font=("Segoe UI", fs(10)), bg=cd_col, fg=mut_col).pack(pady=20)
                return
                
            for f in files:
                row = tk.Frame(list_frame, bg=c2_col)
                row.pack(fill="x", pady=4)
                
                size_mb = os.path.getsize(os.path.join(saved_dir, f)) / (1024 * 1024)
                import datetime
                mtime = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(saved_dir, f))).strftime("%Y-%m-%d %H:%M")
                
                info = f"{f}\n{size_mb:.1f} MB  •  {mtime}"
                tk.Label(row, text=info, font=("Segoe UI", fs(9)), bg=c2_col, fg=txt_col, justify="left", anchor="w").pack(side="left", padx=10, pady=8)
                
                btn_frame = tk.Frame(row, bg=c2_col)
                btn_frame.pack(side="right", padx=10, pady=8)
                
                def load_file(filename=f):
                    filepath = os.path.join(saved_dir, filename)
                    popup.destroy()
                    self._do_load_audit(filepath)
                    
                def delete_file(filename=f):
                    filepath = os.path.join(saved_dir, filename)
                    try:
                        os.remove(filepath)
                        refresh_list()
                    except Exception as e:
                        print("Error deleting:", e)
                        
                ctk.CTkButton(btn_frame, text="Load", width=60, font=("Segoe UI", cfs(9)), fg_color=brand_col, text_color="#111114", hover_color=brand2_col, command=load_file).pack(side="left", padx=4)
                ctk.CTkButton(btn_frame, text="Delete", width=60, font=("Segoe UI", cfs(9)), fg_color="#3F3F46", text_color=txt_col, hover_color=danger_col, command=delete_file).pack(side="left", padx=4)

        refresh_list()

    def _do_load_audit(self, filepath):
        if not filepath:
            return

        # Stop current
        self._stop_crawl()
        self._clear_audit()
        
        try:
            target_path = (
                self.db_engine.db_path if self.db_engine
                else os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'audit_session.duckdb')
            )
            if self.db_engine:
                self.db_engine.close()
                self.db_engine = None
                
            shutil.copy2(filepath, target_path)
            
            # Reinit engine
            from boost_it.repositories.database import DuckDBStorageEngine
            self.db_engine = DuckDBStorageEngine(target_path, reset=False)
            
            # Fetch total count to pass to _on_done
            with self.db_engine.get_connection() as conn:
                try:
                    count = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
                except:
                    count = 0
            
            self._audit_loaded = True
            self._empty_frame.place_forget()
            
            # Hide load/clear overlay in topbar
            self._topbar_domain_btn.configure(text=f"Loaded: {os.path.basename(filepath)}", state="normal")
            self._topbar_domain_btn.pack(side="left")
            
            self._loading_audit = True   # so the status bar says "Loaded audit", not "Stopped"
            self._on_done(count, stopped=True)
            self.status_var.set(f"  Audit loaded successfully.")
            # Compute health score for loaded audit
            self.after(1200, self._update_health_score)
            # Enable Save / Clear and the Export & Share menu for the loaded audit
            self._has_audit = True
            self._update_action_states()
            
        except Exception as e:
            self.status_var.set(f"  Error loading audit: {e}")
            print(f"Error loading: {e}")

        
    def _stop_crawl(self):
        stop_crawl()
        self.stop_btn.configure(state="disabled", fg_color="#24242A", text_color="#71717A", hover_color="#24242A", text="Stopping...")
        self.pause_btn.configure(state="disabled", fg_color="#18181C", text_color="#71717A")

    def _toggle_pause(self):
        if not self._is_crawl:
            return
        if self._is_paused:
            # Resume
            resume_crawl()
            self._is_paused = False
            self.pause_btn.configure(text="Pause", fg_color=C["card2"], text_color=C["text"])
            self.prog_label.config(text=self.prog_label.cget("text").replace(" [PAUSED]", ""))
        else:
            # Pause
            pause_crawl()
            self._is_paused = True
            self.pause_btn.configure(text="Resume", fg_color=C["brand"], text_color="#111114")
            self.prog_label.config(text=self.prog_label.cget("text") + " [PAUSED]")

    def _clear_audit(self):
        """Wipe the current audit results and return the UI to its initial empty state."""
        # Close & reset the database
        if self.db_engine is not None:
            try:
                self.db_engine.stop_and_flush()
            except Exception:
                pass
            try:
                self.db_engine.close()
            except Exception:
                pass
            self.db_engine = None
        # Reinitialise a fresh (empty) DB so the engine is ready for the next crawl
        try:
            self.db_engine = DuckDBStorageEngine(os.path.join(os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior'), "audit_session.duckdb"), reset=True)
        except Exception:
            self.db_engine = None

        # Flush the UI event queue
        while not self.ui_queue.empty():
            try:
                self.ui_queue.get_nowait()
            except queue.Empty:
                break
        self.stat_pages   = 0
        self.stat_errors  = 0
        self.stat_warnings = 0
        self.stat_notices = 0
        self.stat_broken  = 0
        self.stat_no_alt  = 0
        self._is_crawl    = False
        self._audit_loaded = False
        self._hide_noindex_banner()
        self.badge_counts = {k: 0 for k in self.badge_counts}

        # Invalidate dashboard cache
        self._issues_data_cache    = None
        self._issues_cache_valid   = False
        self._issues_cards_rendered = False
        self._issues_fetching      = False
        self._issues_token        += 1

        # Clear all treeview rows
        for tree in self._trees.values():
            tree.delete(*tree.get_children())

        # Reset KPI stat cards
        for key, var in self._stat_vars.items():
            var.set("0")

        # Reset all sidebar badges to blank
        for var in self._badge_vars.values():
            var.set("")

        # Reset button states
        self._has_audit = False
        self._update_action_states()
        # Reset health score badge
        self._set_score_display()
        self._site_unreachable = False
        self._result_prefix = None

        # Reset progress bar + labels
        self.progress_var.set(0)
        self.prog_pct_var.set("")
        self.prog_label.config(text="Ready", fg=C["muted"])
        if hasattr(self, "_status_counts_var"):
            self._status_counts_var.set("")   # the site-wide HTTP status line belonged to the cleared audit
        self.status_var.set("  Audit cleared. Ready for a new crawl.")

        # Reset topbar to blank/placeholder
        self._topbar_domain_var.set("  No audit loaded  ")
        self._topbar_domain_btn.configure(text_color=C["muted"])
        self._topbar_pages_var.set("")

        # Show the empty-state overlay so the content area is clean
        self._empty_frame.lift()
        self._empty_frame.place(relx=0, rely=0, relwidth=1, relheight=1)

    def _on_done(self, total, stopped):
        self._run_on_ui_thread(self._finish, total, stopped)

    def _finish(self, total, stopped):
        self._is_crawl = False
        self._is_paused = False
        self._restore_quick_scan_limits()
        self._has_audit = True
        self._update_action_states()   # back to Start / Quick Scan, enables the menus
        self.progress_var.set(100)
        self.prog_pct_var.set("100%")
        # The final line ("… crawled · N with issues") is set from the stored crawl by
        # _set_result_summary once the badge refresh has run; this is the interim text.
        loaded = getattr(self, "_loading_audit", False)
        self._loading_audit = False
        self._result_prefix = ("Loaded audit —" if loaded else
                               "Stopped —" if stopped else "Complete —")
        msg = f"{self._result_prefix} {_plural(total, 'page')} crawled"
        self.prog_label.config(text=msg, fg=C["success"])
        self.status_var.set("  Finalizing results...")
        # Update topbar pages label
        self._topbar_pages_var.set("")
        unreachable = [False]  # set by _bg_flush, read by _on_flushed

        def _bg_flush():
            # Ensure all batch writes are flushed and visible to the read connection
            if self.db_engine:
                try:
                    self.db_engine.stop_and_flush()
                    try:
                        from boost_it.repositories.page_repository import PageRepository
                        unreachable[0] = PageRepository(self.db_engine).site_was_unreachable()
                    except Exception as exc:
                        print("Reachability check error:", exc)
                    if hasattr(self.db_engine, "sync_cross_page_issues"):
                        self.db_engine.sync_cross_page_issues()
                    # Cross-page validators. These existed but were never called,
                    # so canonical chains, hreflang reciprocity and orphan pages
                    # were silently absent from every audit.
                    try:
                        from boost_it.repositories.page_repository import PageRepository
                        repo = PageRepository(self.db_engine)
                        repo.validate_canonicals()
                        repo.validate_hreflangs()
                        repo.calculate_orphans()
                    except Exception as exc:
                        print("Cross-page validation error:", exc)

                    # Optional: resolve outbound links, then flag the pages that
                    # contain a broken one.
                    try:
                        settings = load_settings()
                        if not stopped and settings.get("check_external_links"):
                            from external_links import check_external_links
                            check_external_links(
                                self.db_engine, limit=500,
                                timeout=int(settings.get("request_timeout", 10) or 10),
                                verify=bool(settings.get("verify_ssl", True)),
                                user_agent=settings.get("user_agent", "Mozilla/5.0"),
                                deadline_seconds=120,
                            )
                            self.db_engine.flag_broken_external_links()
                    except Exception as exc:
                        print("External link check error:", exc)

                    # Flatten pages.issues into issue_occurrences (issue-level counts)
                    if hasattr(self.db_engine, "rebuild_issue_index"):
                        self.db_engine.rebuild_issue_index()

                    if hasattr(self.db_engine, "_main_conn") and self.db_engine._main_conn:
                        self.db_engine._main_conn.execute("CHECKPOINT")
                except Exception:
                    pass
            self._run_on_ui_thread(_on_flushed)

        def _on_flushed():
            site_unreachable = unreachable[0] and not stopped
            self._site_unreachable = site_unreachable
            if site_unreachable:
                # Every request failed (DNS, refused, timeout, SSL). Don't present this
                # as a finished audit with a 0/100 score; tell the user what happened.
                self.status_var.set("  Couldn't reach this site. Check the address and your connection, then try again.")
                self.prog_label.config(text="Site unreachable — no pages could be loaded", fg=C["muted"])
            else:
                self.status_var.set("  Audit complete. Open Issues & Overview for the fix list.")
            # Invalidate dashboard cache
            self._issues_data_cache = None
            self._issues_cache_valid = False
            self._issues_cards_rendered = False
            self._issues_token += 1
            self._issues_fetching = False
            # Refresh badges and table AFTER all data is visible (badges in worker thread)
            self._refresh_all_badges(async_mode=True)
            # Final refresh of the open table. If it already filled in during the
            # crawl, merge in place so ticked rows, selection and scroll survive.
            _tab = getattr(self, "_active", None)
            _tree = self._trees.get(_tab) if _tab else None
            if _tree is not None and _tree.get_children():
                self._live_refresh(_tab, _tree)
            else:
                self._apply_search()
            if hasattr(self, "_active") and self._active == "Issues Dashboard":
                self._update_issues_dashboard(async_mode=True, force=True)
            # ── Feature 1: Compute & display Site Health Score ─────────────────
            # Reads its own aggregate, so it no longer races the async badge worker.
            self._update_health_score()
            if site_unreachable:
                # A 0/100 "No Data" score reads as "your site is terrible"; it was never reached.
                self._set_score_display("  Site unreachable  ", bg="#3F3F46", fg="#FFFFFF")
                self._is_quick_scan = False
                # The checklist would otherwise keep showing the previous audit's results.
                if getattr(self, "_active", None) == "Pre-Launch Checklist":
                    self.after(1000, self._refresh_prelaunch_checklist)
                # Deferred like the noindex alert: a modal opened inside the queued UI
                # callback would block _drain_ui_events while it is still running.
                self.after(300, lambda: messagebox.showwarning(
                    "Couldn't reach this site",
                    "None of the pages could be loaded, so there is nothing to audit.\n\n"
                    "Check that:\n"
                    "  • the address is spelled correctly\n"
                    "  • the site is online and opens in your browser\n"
                    "  • your internet connection or VPN is working\n\n"
                    "Local or staging site? Make sure its server is running, and check "
                    "http:// vs https:// in the address. For self-signed certificates, untick "
                    "\"Verify SSL certificates\" in Settings > Network.",
                ))
                return
            # ── Feature 2: Noindex Warning (only on fresh crawl, not on load) ──
            if not stopped and not getattr(self, "_is_quick_scan", False):
                self.after(800, self._check_noindex_alert)
            elif not stopped:
                # Quick scan also checks noindex
                self.after(800, self._check_noindex_alert)
            self._is_quick_scan = False
            # ── Feature 5: Invalidate Pre-Launch Checklist cache ────────────
            if hasattr(self, "_active") and self._active == "Pre-Launch Checklist":
                self.after(1000, self._refresh_prelaunch_checklist)

        import threading
        threading.Thread(target=_bg_flush, daemon=True).start()

    def _refresh_all_badges(self, async_mode=False):
        if not self.db_engine: return
        if async_mode:
            threading.Thread(target=self._refresh_all_badges_worker, daemon=True).start()
        else:
            self._refresh_all_badges_worker()

    def _refresh_all_badges_worker(self):
        if not self.db_engine: return
        conn = None
        try:
            # Fast path: DuckDB vectorized single-pass badge query (PERF-DB-02)
            if hasattr(self.db_engine, "get_badge_counts"):
                try:
                    counts = self.db_engine.get_badge_counts()
                    if counts:
                        from boost_it.repositories.page_repository import PageRepository
                        card_counts = PageRepository(self.db_engine).get_broken_and_no_alt_counts()
                        applied = [False]
                        def _apply_counts(counts=counts):
                            if applied[0]: return
                            try:
                                if not self.winfo_exists(): return
                            except Exception:
                                return
                            applied[0] = True
                            for tab, count in counts.items():
                                self._set_badge(tab, count)
                            if "All Pages" in counts:
                                self._stat_vars["pages"].set(str(counts["All Pages"]))
                                self.stat_pages = counts["All Pages"]
                            if "Errors" in counts:
                                self._stat_vars["errors"].set(str(counts["Errors"]))
                                self.stat_errors = counts["Errors"]
                            if "Warnings" in counts:
                                self._stat_vars["warnings"].set(str(counts["Warnings"]))
                                self.stat_warnings = counts["Warnings"]
                            if "Notices" in counts:
                                self._stat_vars["notices"].set(str(counts["Notices"]))
                                self.stat_notices = counts["Notices"]
                            # Broken / No Alt Text: also right after loading a saved audit
                            self._apply_card_counts(card_counts)
                            self._set_result_summary(counts)
                            # Update dynamic status-code bar (UX-FLAW-02)
                            if hasattr(self, "_status_counts_var") and self.db_engine:
                                from boost_it.repositories.page_repository import PageRepository
                                repo = PageRepository(self.db_engine)
                                summary = repo.get_status_code_summary()
                                if any(summary.values()):
                                    self._status_counts_var.set(
                                        self._status_summary_text(summary)
                                    )
                        if threading.current_thread() is threading.main_thread():
                            _apply_counts()
                        else:
                            self._run_on_ui_thread(_apply_counts)
                        return
                except Exception:
                    pass  # Fall through to per-tab loop if vectorized query fails

            from boost_it.repositories.page_repository import PageRepository
            repo = PageRepository(self.db_engine)

            if not repo.has_pages_table():
                return

            counts = {}
            card_counts = repo.get_broken_and_no_alt_counts()
            for icon, tab in SIDEBAR_ITEMS:
                if tab == "Issues Dashboard":
                    try:
                        counts[tab] = repo.get_issues_count()
                    except Exception:
                        pass
                    continue

                if tab == "Duplicates":
                    try:
                        counts[tab] = repo.get_duplicate_titles_count() + repo.get_duplicate_descriptions_count()
                    except Exception:
                        pass
                    continue

                if tab == "Server Logs":
                    try:
                        from boost_it.repositories.log_repository import LogRepository
                        counts[tab] = len(self.db_engine.get_orphan_pages()) if hasattr(self.db_engine, "get_orphan_pages") else 0
                    except Exception:
                        pass
                    continue

                try:
                    tab_columns = TAB_COLUMNS.get(tab, [])
                    counts[tab] = repo.get_tab_count(tab, "", "All Columns", tab_columns, ignore_search=True)
                except Exception as e:
                    print(f"Error computing badge for {tab}: {e}")

            applied = [False]
            def _apply_counts():
                if applied[0]:
                    return
                try:
                    if not self.winfo_exists():
                        return
                except Exception:
                    return
                applied[0] = True
                for tab, count in counts.items():
                    self._set_badge(tab, count)

                # Update top KPI stat vars as well
                if "All Pages" in counts:
                    self._stat_vars["pages"].set(str(counts["All Pages"]))
                    self.stat_pages = counts["All Pages"]
                if "Errors" in counts:
                    self._stat_vars["errors"].set(str(counts["Errors"]))
                    self.stat_errors = counts["Errors"]
                if "Warnings" in counts:
                    self._stat_vars["warnings"].set(str(counts["Warnings"]))
                    self.stat_warnings = counts["Warnings"]
                if "Notices" in counts:
                    self._stat_vars["notices"].set(str(counts["Notices"]))
                    self.stat_notices = counts["Notices"]
                # Broken / No Alt Text: also right after loading a saved audit
                self._apply_card_counts(card_counts)
                self._set_result_summary(counts)

                # Update dynamic status-code bar (UX-FLAW-02)
                if hasattr(self, "_status_counts_var") and self.db_engine:
                    try:
                        summary = repo.get_status_code_summary()
                        if any(summary.values()):
                            self._status_counts_var.set(
                                self._status_summary_text(summary)
                            )
                    except Exception:
                        pass

            if threading.current_thread() is threading.main_thread():
                _apply_counts()
            else:
                self._run_on_ui_thread(_apply_counts)
        except Exception as e:
            print(f"Error refreshing badges: {e}")
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass

    @staticmethod
    def _status_summary_text(summary):
        """Site-wide HTTP status line shown next to each table's title.

        'broken' is the same count as the Broken card (4xx/5xx or no response).
        """
        return (f"Site HTTP status:  {summary['ok']:,} OK  \u00b7  "
                f"{_plural(summary['redir'], 'redirect')}  \u00b7  {summary['err']:,} broken")

    def _set_result_summary(self, counts):
        """Status-bar result line, from the stored crawl once everything is flushed.

        Replaces "10 issues found", which added up pages-with-errors, -warnings and
        -notices, so pages were counted more than once.
        """
        if getattr(self, "_is_crawl", False) or getattr(self, "_site_unreachable", False):
            return
        prefix = getattr(self, "_result_prefix", None)
        if not prefix or "All Pages" not in counts:
            return
        pages = counts.get("All Pages", 0)
        with_issues = counts.get("Issues Only", 0)
        self.prog_label.config(
            text=f"{prefix} {_plural(pages, 'page')} crawled  \u00b7  {with_issues:,} with issues",
            fg=C["success"])

    def _apply_card_counts(self, card_counts):
        """Set the Broken and No Alt Text cards from stored-crawl counts.

        Live crawls fill these from per-page events; a loaded audit has none, so
        without this the cards stayed at 0 or showed the previous crawl's numbers.
        """
        if not card_counts:
            return
        self.stat_broken = int(card_counts.get("broken", 0))
        self.stat_no_alt = int(card_counts.get("no_alt", 0))
        self._stat_vars["broken"].set(str(self.stat_broken))
        self._stat_vars["no_alt"].set(str(self.stat_no_alt))

    def _set_badge(self, tab, count):
        if tab in self._badge_vars:
            if count > 0:
                val = str(count)
            elif self.stat_pages > 0 and tab in ("Errors", "Warnings", "Notices", "Issues Only", "All Pages"):
                val = "0"
            else:
                val = ""
            self._badge_vars[tab].set(val)

    def _apply_search(self, async_mode=True):
        tab = self._active
        if tab == "Duplicates":
            self._update_dup_panel()
            return
        if tab == "Server Logs":
            self._refresh_log_subview()
            return
        if tab == "Issues Dashboard":
            self._update_issues_dashboard(async_mode=async_mode)
            return

        tree = self._trees.get(tab)
        if not tree or not self.db_engine:
            return

        # Threaded + chunked search
        self._search_token = getattr(self, "_search_token", 0) + 1
        my_token = self._search_token

        q = self.search_var.get().strip().lower()
        f_col = self.filter_col_var.get()
        sort_col = self._sort_col
        sort_rev = self._sort_rev
        tab_columns = TAB_COLUMNS.get(tab, [])
        offset = getattr(self, '_offset', 0)

        from boost_it.repositories.page_repository import PageRepository
        repo = PageRepository(self.db_engine)

        if not async_mode and threading.current_thread() is threading.main_thread():
            children = tree.get_children()
            if children:
                tree.delete(*children)
            try:
                rows = repo.fetch_pages_for_tab(tab, q, f_col, sort_col, sort_rev, tab_columns, 1000, offset)
                for idx, r in enumerate(rows):
                    cols = TAB_COLUMNS.get(tab, [])
                    vals = tuple(_fmt(r.get(c[1], "")) for c in cols)
                    tag = _table_row_tag(tab, r, idx)
                    tree.insert("", "end", text="☐", values=vals, tags=(tag,))
                n = len(rows)
                self._row_count_var.set(f"  ({n}+ rows)" if n == 1000 else f"  ({_plural(n, 'row')})")
            except Exception as e:
                print("SEARCH QUERY ERROR (sync):", e)
            return

        def _schedule_inserts(rows, start, total=None):
            if self._search_token != my_token or self._active != tab:
                return
            end = min(start + 50, len(rows))
            for idx in range(start, end):
                r = rows[idx]
                cols = TAB_COLUMNS.get(tab, [])
                vals = tuple(_fmt(r.get(c[1], "")) for c in cols)
                tag = _table_row_tag(tab, r, idx)
                tree.insert("", "end", text="☐", values=vals, tags=(tag,))
            
            if end < len(rows):
                self.after(5, _schedule_inserts, rows, end, total)
            else:
                n = len(rows)
                if total and total > n:
                    self._row_count_var.set(
                        f"  ({n:,} of {_plural(total, 'row')} shown — export for the rest)")
                else:
                    self._row_count_var.set(f"  ({_plural(n, 'row')})")

        def _bg_search():
            try:
                rows = repo.fetch_pages_for_tab(tab, q, f_col, sort_col, sort_rev, tab_columns, 1000, offset)
                try:
                    total = repo.get_tab_count(tab, q, f_col, tab_columns, ignore_search=False)
                except Exception:
                    total = len(rows)
                self._run_on_ui_thread(_schedule_inserts, rows, 0, total)
            except Exception as e:
                print("SEARCH QUERY ERROR:", e)

        def _start_search():
            import threading
            threading.Thread(target=_bg_search, daemon=True).start()

        def _chunk_delete(items, start):
            if self._search_token != my_token or self._active != tab:
                return
            end = min(start + 500, len(items))
            if start < end:
                tree.delete(*items[start:end])
            if end < len(items):
                self.after(5, _chunk_delete, items, end)
            else:
                _start_search()

        children = tree.get_children()
        self._row_count_var.set("  (Loading...)")
        if children:
            _chunk_delete(children, 0)
        else:
            _start_search()

    # ── Live table during a crawl ─────────────────────────────────────────────
    # The table used to load only when a view was opened and once after the crawl,
    # so it read "0 rows" while the sidebar counted pages. While a crawl runs, the
    # open table is now re-queried every LIVE_TABLE_MS and merged in place: new
    # rows are inserted, changed rows updated, nothing is cleared, so scroll
    # position, the selected row and ticked checkboxes survive each refresh.
    LIVE_TABLE_MS = 2000

    def _start_live_table(self):
        self._live_table_busy = False
        job = getattr(self, "_live_table_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._live_table_job = None
        self._schedule_live_table()

    def _schedule_live_table(self):
        if not getattr(self, "_is_crawl", False):
            self._live_table_job = None
            return
        try:
            self._live_table_job = self.after(self.LIVE_TABLE_MS, self._live_table_tick)
        except Exception:
            self._live_table_job = None

    def _live_table_tick(self):
        self._live_table_job = None
        if not getattr(self, "_is_crawl", False):
            return
        tab = getattr(self, "_active", None)
        tree = self._trees.get(tab) if tab else None
        if (tree is not None and self.db_engine is not None
                and not getattr(self, "_is_paused", False)
                and not getattr(self, "_live_table_busy", False)):
            self._live_refresh(tab, tree)
        self._schedule_live_table()

    def _live_refresh(self, tab, tree, sync=False):
        """Re-query the open table and merge the result into it (see above)."""
        token = getattr(self, "_search_token", 0)
        q = self.search_var.get().strip().lower()
        f_col = self.filter_col_var.get()
        sort_col, sort_rev = self._sort_col, self._sort_rev
        tab_columns = TAB_COLUMNS.get(tab, [])
        offset = getattr(self, "_offset", 0)
        from boost_it.repositories.page_repository import PageRepository
        repo = PageRepository(self.db_engine)

        def _apply(rows, total):
            self._live_table_busy = False
            # A full reload started meanwhile (view switch, search, sort): let it win.
            if getattr(self, "_search_token", 0) != token or self._active != tab:
                return
            try:
                self._merge_rows_into_tree(tree, tab, rows)
            except Exception as e:
                print("Live table merge error:", e)
                return
            n = len(rows)
            suffix = " so far" if getattr(self, "_is_crawl", False) else ""
            # Only a full page (1,000 rows) means there are more to show; a count
            # just above n is the crawl writing pages between the two queries.
            if n >= 1000 and total and total > n:
                self._row_count_var.set(f"  ({n:,} of {_plural(total, 'row')} shown{suffix} — export for the rest)")
            else:
                self._row_count_var.set(f"  ({_plural(n, 'row')}{suffix})")

        def _fetch():
            try:
                rows = repo.fetch_pages_for_tab(tab, q, f_col, sort_col, sort_rev, tab_columns, 1000, offset)
                try:
                    total = repo.get_tab_count(tab, q, f_col, tab_columns, ignore_search=False)
                except Exception:
                    total = len(rows)
            except Exception as e:
                print("Live table query error:", e)
                self._live_table_busy = False
                return
            if sync:
                _apply(rows, total)
            else:
                self._run_on_ui_thread(_apply, rows, total)

        self._live_table_busy = True
        if sync:
            _fetch()
        else:
            threading.Thread(target=_fetch, daemon=True).start()

    def _merge_rows_into_tree(self, tree, tab, rows):
        """Make `tree` show `rows` in order, reusing existing items.

        Items are matched on their first two column values (plus an occurrence
        number for repeats, e.g. the same link twice on one page), so an item's
        checkbox state and the selection are kept.
        """
        cols = TAB_COLUMNS.get(tab, [])

        def _key(values, seen):
            base = (str(values[0]) if len(values) > 0 else "",
                    str(values[1]) if len(values) > 1 else "")
            n = seen.get(base, 0)
            seen[base] = n + 1
            return base + (n,)

        existing, seen = {}, {}
        for iid in tree.get_children():
            existing[_key(tree.item(iid, "values"), seen)] = iid

        hovered = getattr(self, "_hovered_iid", None)
        seen = {}
        for idx, r in enumerate(rows):
            vals = tuple(_fmt(r.get(c[1], "")) for c in cols)
            tag = _table_row_tag(tab, r, idx)
            iid = existing.pop(_key(vals, seen), None)
            if iid is None:
                tree.insert("", idx, text="\u2610", values=vals, tags=(tag,))
                continue
            if tuple(str(v) for v in tree.item(iid, "values")) != tuple(str(v) for v in vals):
                tree.item(iid, values=vals)
            if iid == hovered:
                self._hovered_tags = (tag,)       # restored when the pointer moves off
            elif tuple(tree.item(iid, "tags")) != (tag,):
                tree.item(iid, tags=(tag,))
            if tree.index(iid) != idx:
                tree.move(iid, "", idx)
        for iid in existing.values():
            if iid == hovered:
                self._hovered_iid, self._hovered_tags = None, None
            tree.delete(iid)

    def _sort_tree(self, tree, col):
        self._sort_col = col
        self._sort_rev = getattr(self, '_sort_rev', False)
        self._sort_rev = not self._sort_rev

        for c in tree["columns"]:
            txt = tree.heading(c)["text"].replace(" ▲", "").replace(" ▼", "").replace(" ?", "")
            if c == col:
                txt += " ▼" if self._sort_rev else " ▲"
            tree.heading(c, text=txt)

        self._apply_search()


    # ── SEMRUSH-STYLE OVERVIEW & ISSUES DASHBOARD ───────────────────────────

    def _build_issues_dashboard_frame(self, parent):
        container = tk.Frame(parent, bg=C["bg"])
        container.pack(fill="both", expand=True)

        pw = tk.PanedWindow(container, orient="horizontal", bd=0, sashwidth=4, bg=C["border"])
        pw.pack(fill="both", expand=True, padx=14, pady=10)
        self._issues_pw = pw

        # -----------------
        # LEFT PANE (Issues List)
        # -----------------
        left_pane = tk.Frame(pw, bg=C["bg"])
        pw.add(left_pane, minsize=400)

        # 1. Top Filter & Search Bar
        filter_bar = tk.Frame(left_pane, bg=C["card2"], highlightthickness=1, highlightbackground=C["border"])
        filter_bar.pack(fill="x", pady=(0, 10))
        filter_row1 = tk.Frame(filter_bar, bg=C["card2"])
        filter_row1.pack(fill="x")
        filter_row2 = tk.Frame(filter_bar, bg=C["card2"])
        filter_row2.pack(fill="x")

        # Search box
        search_f = tk.Frame(filter_row1, bg=C["card2"])
        search_f.pack(side="left", padx=(10, 14), pady=8)
        self._issue_search_var = tk.StringVar()
        s_ent = ctk.CTkEntry(
            search_f, textvariable=self._issue_search_var,
            placeholder_text="Filter issues (e.g. 404, title, h1)...", placeholder_text_color="#8B8B95",
            font=("Segoe UI", cfs(10)), height=30, width=220,
            fg_color=C["input"], text_color=C["text"],
            border_color=C["border"], border_width=1, corner_radius=6
        )
        s_ent.pack(side="left")
        s_ent.bind("<KeyRelease>", lambda e: self._filter_issue_cards())
        self._attach_hint(s_ent, self._issue_search_var, "Filter issues (e.g. 404, title, h1)...")

        # Category pills
        cat_f = tk.Frame(filter_row2, bg=C["card2"])
        cat_f.pack(side="left", fill="x", expand=True, padx=(10, 0), pady=(0, 8))
        tk.Label(cat_f, text="Categories:", font=("Segoe UI", fs(9)), bg=C["card2"], fg=C["muted"]).pack(side="left", padx=(0, 6))

        self._active_issue_cat = "All"
        self._cat_buttons = {}
        cats = [
            ("All", "All"),
            ("Crawlability", "Crawlability"),
            ("Meta Tags", "Meta"),
            ("Content", "Content"),
            ("Images & CSS", "Assets"),
        ]
        for label, cat_key in cats:
            btn = ctk.CTkButton(
                cat_f, text=label, font=("Segoe UI", cfs(9), "bold" if cat_key == "All" else "normal"),
                fg_color=C["brand"] if cat_key == "All" else C["card"],
                text_color="#111114" if cat_key == "All" else C["text"],
                hover_color=C["brand2"] if cat_key == "All" else "#27272A",
                corner_radius=14, height=26, width=40, cursor="hand2",   # width = minimum; grows with text
                command=lambda k=cat_key: self._set_issue_category(k)
            )
            btn.pack(side="left", padx=2)
            self._cat_buttons[cat_key] = btn

        # Severity pills
        sev_f = tk.Frame(filter_row1, bg=C["card2"])
        sev_f.pack(side="right", padx=10, pady=8)
        self._active_issue_sev = None
        self._sev_buttons = {}
        sevs = [
            ("Errors", "Error"),
            ("Warnings", "Warning"),
            ("Notices", "Notice"),
        ]
        for label, sev_key in sevs:
            btn = ctk.CTkButton(
                sev_f, text=label, font=("Segoe UI", cfs(9), "bold"),
                fg_color=C["card"], text_color=C["text"],
                hover_color="#27272A",
                border_color=C["border"], border_width=1,
                corner_radius=6, height=26, width=74, cursor="hand2",
                command=lambda k=sev_key: self._toggle_issue_severity(k)
            )
            btn.pack(side="left", padx=3)
            self._sev_buttons[sev_key] = btn

        # 2. Scrollable Container for Issues
        self._issues_scroll = ctk.CTkScrollableFrame(
            left_pane,
            fg_color=C["bg"],
            bg_color=C["bg"],
            scrollbar_button_color="#27272A",
            scrollbar_button_hover_color="#3F3F46",
            corner_radius=0
        )
        self._issues_scroll.pack(fill="both", expand=True)

        # -----------------
        # RIGHT PANE (Affected URLs Tree)
        # -----------------
        right_pane = tk.Frame(pw, bg=C["bg"])
        pw.add(right_pane, minsize=500)
        
        title_f = tk.Frame(right_pane, bg=C["card2"], highlightthickness=1, highlightbackground=C["border"])
        title_f.pack(fill="x", pady=(0, 10))
        self._issues_table_title_var = tk.StringVar(value="Click an issue on the left to list the affected URLs")
        tk.Label(title_f, textvariable=self._issues_table_title_var, font=("Segoe UI", fs(11), "bold"), bg=C["card2"], fg=C["text"]).pack(side="left", padx=14, pady=11)
        
        ctk.CTkButton(
            title_f, text="Export CSV", font=("Segoe UI", cfs(9)), height=26, width=70,
            fg_color=C["card"], text_color=C["text"], hover_color="#24242A",
            border_color=C["border"], border_width=1,
            command=self._export_issues_dashboard_tree
        ).pack(side="right", padx=14)
        
        cols = TAB_COLUMNS.get("Issues Only", [])
        self._issues_dashboard_tree = self._build_tree_frame(right_pane, cols)
        self._issue_cards_data = []
        self._issue_group_headers = {}

    def _set_issue_category(self, cat_key):
        self._active_issue_cat = cat_key
        for k, b in self._cat_buttons.items():
            if k == cat_key:
                b.configure(fg_color=C["brand"], text_color="#111114", font=("Segoe UI", cfs(9), "bold"))
            else:
                b.configure(fg_color=C["card"], text_color=C["text"], font=("Segoe UI", cfs(9)))
        self._filter_issue_cards()

    def _toggle_issue_severity(self, sev_key):
        if self._active_issue_sev == sev_key:
            self._active_issue_sev = None
            for k, b in self._sev_buttons.items():
                b.configure(fg_color=C["card"], text_color=C["text"], border_color=C["border"])
        else:
            self._active_issue_sev = sev_key
            for k, b in self._sev_buttons.items():
                if k == sev_key:
                    b.configure(fg_color=C["brand"], text_color="#111114", border_color=C["brand"])
                else:
                    b.configure(fg_color=C["card"], text_color=C["text"], border_color=C["border"])
        self._filter_issue_cards()

    @staticmethod
    def _issue_group_label(title, n):
        """'ERRORS · 3 issue types' — the cards count issue types, the stat cards count pages."""
        return f"{title} \u00b7 {_plural(n, 'issue type')}"

    def _filter_issue_cards(self):
        q = (self._issue_search_var.get() or "").lower().strip()
        cat = self._active_issue_cat
        sev = self._active_issue_sev

        def _matches(item):
            return ((cat == "All" or item["cat"] == cat)
                    and (sev is None or item["sev"] == sev)
                    and (not q or q in item["text"].lower()))

        # pack() appends to the end of the scroll frame, so headers and cards must be
        # re-packed together, group by group. Packing the cards first and the headers
        # afterwards (as this used to) put every "ERRORS / WARNINGS / NOTICES" heading
        # below all of the cards, leaving the cards with no severity grouping at all.
        for item in self._issue_cards_data:
            item["frame"].pack_forget()
        for grp in self._issue_group_headers.values():
            grp["header"].pack_forget()
            if grp.get("empty_frame"):
                grp["empty_frame"].pack_forget()

        for grp in self._issue_group_headers.values():  # dict order = Error, Warning, Notice
            visible = [item for item in self._issue_cards_data
                       if item.get("group", item["sev"]) == grp["sev"] and _matches(item)]
            empty_frame = grp.get("empty_frame")
            if visible:
                grp["header"].pack(fill="x", pady=(14, 4))
                grp["label"].configure(text=self._issue_group_label(grp['title'], len(visible)))
                for item in visible:
                    item["frame"].pack(fill="x", pady=3)
            elif empty_frame and (sev is None or sev == grp["sev"]) and (cat == "All") and (not q):
                grp["header"].pack(fill="x", pady=(14, 4))
                grp["label"].configure(text=self._issue_group_label(grp['title'], 0))
                empty_frame.pack(fill="x", pady=3)

    def _create_issue_card(self, parent, itm, color=None):
        outer = tk.Frame(parent, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        outer.pack(fill="x", pady=3)

        top_row = tk.Frame(outer, bg=C["card"])
        top_row.pack(fill="x", padx=14, pady=10)

        left_f = tk.Frame(top_row, bg=C["card"])  # packed after right_f, see below

        title_f = tk.Frame(left_f, bg=C["card"])
        title_f.pack(fill="x", anchor="w")

        # Severity pill, so a card reads as Error / Warning / Notice on its own (unknown
        # severities are grouped under Notices by the controller, so fall back to that).
        _pill_text, _pill_bg, _pill_fg = SEVERITY_PILLS.get(itm.get("sev"), SEVERITY_PILLS["Notice"])
        sev_pill = tk.Label(title_f, text=_pill_text, font=("Segoe UI", fs(8, small=True), "bold"),
                            bg=_pill_bg, fg=_pill_fg, padx=6, pady=1, cursor="hand2")
        sev_pill.pack(side="left", padx=(0, 8))

        # anchor="w" so a long title is cut at its end on narrow panels, not on both sides.
        tk.Label(title_f, text=itm['title'], font=("Segoe UI", fs(10), "bold"), bg=C["card"], fg=C["text"],
                 anchor="w").pack(side="left")

        # Lazy "How to fix" guide frame
        fix_frame_holder = [None]
        # Second row: "4 pages · Meta · How to fix". Keeping the count and category here
        # leaves the first row for the severity pill and the issue title, which needs the room.
        howto_row = tk.Frame(left_f, bg=C["card"])
        howto_row.pack(anchor="w", fill="x", pady=(2, 0))
        _n = itm['count']
        tk.Label(howto_row, text=_plural(_n, "page"), font=("Segoe UI", fs(9), "bold"), bg=C["card"],
                 fg=C["text"]).pack(side="left")
        tk.Label(howto_row, text=f"·  {itm['cat']}  ·", font=("Segoe UI", fs(9)), bg=C["card"],
                 fg=C["muted"]).pack(side="left", padx=(6, 6))
        howto_lbl = tk.Label(
            howto_row, text="How to fix ▾", font=("Segoe UI", fs(9)),
            bg=C["card"], fg=C["brand2"], cursor="hand2"
        )
        howto_lbl.pack(side="left")

        def _toggle_howto(event=None):
            if fix_frame_holder[0] is not None and fix_frame_holder[0].winfo_manager() == "pack":
                fix_frame_holder[0].pack_forget()
                howto_lbl.configure(text="How to fix ▾")
            else:
                if fix_frame_holder[0] is None:
                    guide = HOW_TO_FIX_GUIDES.get(itm.get("guide_key"), HOW_TO_FIX_GUIDES["default"])
                    fix_f = tk.Frame(outer, bg=C["card2"], highlightthickness=1, highlightbackground=C["border"])
                    fix_inner = tk.Frame(fix_f, bg=C["card2"])
                    fix_inner.pack(fill="x", padx=12, pady=10)

                    tk.Label(fix_inner, text="💡 Why it matters:", font=("Segoe UI", fs(9), "bold"),
                             bg=C["card2"], fg=C["text"], anchor="w").pack(fill="x")
                    why_lbl = tk.Label(fix_inner, text=guide["why"], font=("Segoe UI", fs(9)),
                             bg=C["card2"], fg=C["text"], anchor="w", justify="left")
                    why_lbl.pack(fill="x", pady=(2, 6))
                    why_lbl.bind("<Configure>", lambda e, l=why_lbl: l.configure(wraplength=e.width - 20) if e.width > 20 else None)

                    tk.Label(fix_inner, text="Recommended Action Steps:", font=("Segoe UI", fs(9), "bold"),
                             bg=C["card2"], fg=C["text"], anchor="w").pack(fill="x")
                    for i, step in enumerate(guide["steps"], 1):
                        step_lbl = tk.Label(fix_inner, text=f"{i}. {step}", font=("Segoe UI", fs(8)),
                                 bg=C["card2"], fg=C["muted"], anchor="w", justify="left")
                        step_lbl.pack(fill="x", padx=8, pady=1)
                        step_lbl.bind("<Configure>", lambda e, l=step_lbl: l.configure(wraplength=e.width - 20) if e.width > 20 else None)
                    fix_frame_holder[0] = fix_f
                fix_frame_holder[0].pack(fill="x", padx=14, pady=(0, 10))
                howto_lbl.configure(text="How to fix ▴")

        howto_lbl.bind("<Enter>", lambda e: howto_lbl.configure(fg=C["text"]))
        howto_lbl.bind("<Leave>", lambda e: howto_lbl.configure(fg=C["brand2"]))
        howto_lbl.bind("<Button-1>", _toggle_howto)

        right_f = tk.Frame(top_row, bg=C["card"])
        # Pack the buttons before the title block: pack() hands out space in packing
        # order, so a long title (now with a severity pill) can no longer squeeze
        # "Export" / "View URLs" off the right edge of the card.
        right_f.pack(side="right")
        left_f.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(right_f, text="Export", font=("Segoe UI", cfs(9)), height=24, width=50,
                      fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
                      command=lambda i=itm['title']: self._export_dashboard_section(i)).pack(side="left", padx=(0, 10))

        def _jump(event=None):
            if hasattr(self, "_populate_issues_table"):
                self._populate_issues_table(itm)
                
        # Bind clicking anywhere on the card to _jump
        for widget in [outer, top_row, left_f, title_f, sev_pill]:
            widget.bind("<Button-1>", _jump)
            widget.configure(cursor="hand2")

        jump_lbl = tk.Label(
            right_f, text="View URLs ➔", font=("Segoe UI", fs(9), "bold"),
            bg=C["card2"], fg=C["text"], padx=10, pady=5, cursor="hand2",
            relief="flat", highlightthickness=1, highlightbackground=C["border"]
        )
        jump_lbl.pack(side="left")
        jump_lbl.bind("<Enter>", lambda e: jump_lbl.configure(bg="#27272A"))
        jump_lbl.bind("<Leave>", lambda e: jump_lbl.configure(bg=C["card2"]))
        jump_lbl.bind("<Button-1>", _jump)

        outer._toggle_howto = _toggle_howto
        outer._fix_frame_holder = fix_frame_holder
        outer._howto_lbl = howto_lbl
        outer._jump_lbl = jump_lbl
        outer._jump = _jump

        return outer

    def _populate_issues_table(self, itm):
        clean_title = itm.get("title", "")
        if hasattr(self, '_issues_table_title_var'):
            self._issues_table_title_var.set(f"Affected URLs: {clean_title}")

        tree = getattr(self, "_issues_dashboard_tree", None)
        if not tree or not self.db_engine: return

        # Increment token so any in-flight insertion from a previous card click is abandoned
        self._issues_table_token = getattr(self, "_issues_table_token", 0) + 1
        my_token = self._issues_table_token

        # Clear tree immediately
        for child in tree.get_children():
            tree.delete(child)

        def _fetch():
            try:
                from boost_it.repositories.page_repository import PageRepository
                repo = PageRepository(self.db_engine)
                rows = repo.get_pages_by_issue_title(clean_title)

                def _chunk_insert(start):
                    if getattr(self, "_issues_table_token", 0) != my_token:
                        return  # Superseded by a newer card click — abandon
                    cols = TAB_COLUMNS.get("Issues Only", [])
                    end = min(start + 50, len(rows))
                    for idx in range(start, end):
                        r = rows[idx]
                        vals = tuple(_fmt(r.get(c[1], "")) for c in cols)
                        status = r.get("status_code", 0) or 0
                        tag = "err" if status >= 400 else ("alt" if idx % 2 == 0 else "ok")
                        tree.insert("", "end", text="☐", values=vals, tags=(tag,))
                    if end < len(rows):
                        self.after(5, _chunk_insert, end)

                def _ui_update():
                    if getattr(self, "_issues_table_token", 0) != my_token:
                        return
                    for child in tree.get_children():
                        tree.delete(child)
                    self.after(0, _chunk_insert, 0)

                self._run_on_ui_thread(_ui_update)
            except Exception as e:
                import logging
                logging.getLogger(__name__).error("Issues table error: %s", e)

        threading.Thread(target=_fetch, daemon=True).start()

    def _fetch_issues_data(self):
        controller = DashboardController(self.db_engine)
        return controller.fetch_issues_summary()

    def _render_issues_cards(self, grouped, async_chunk=True):
        if not hasattr(self, "_issues_scroll"):
            return

        for widget in self._issues_scroll.winfo_children():
            widget.destroy()
        self._issue_cards_data = []
        self._issue_group_headers = {}

        total_issues = sum(len(items) for items in grouped.values()) if grouped else 0
        if not total_issues:
            tk.Label(self._issues_scroll, text="No SEO issues found on crawled pages!",
                     font=("Segoe UI", fs(12), "bold"), bg=C["bg"], fg=C["success"]).pack(pady=40)
            self._issues_cards_rendered = True
            return

        sev_configs = [
            ("Error", "ERRORS", C["text"], "Critical issues affecting indexation and user access"),
            ("Warning", "WARNINGS", C["text"], "Medium priority issues affecting organic ranking and CTR"),
            ("Notice", "NOTICES", C["text"], "Optimization recommendations and technical insights"),
        ]

        flat_items = []
        for sev_key, title, color, desc in sev_configs:
            items = grouped.get(sev_key, [])

            gh = tk.Frame(self._issues_scroll, bg=C["bg"])
            gh_lbl = tk.Label(gh, text=self._issue_group_label(title, len(items)),
                              font=("Segoe UI", fs(11), "bold"), bg=C["bg"], fg=color)
            gh_lbl.pack(side="left")
            gh_desc = tk.Label(gh, text=f"  —  {desc}", font=("Segoe UI", fs(9)), bg=C["bg"], fg=C["muted"], anchor="w")
            
            if items:
                ctk.CTkButton(gh, text="Export CSV", font=("Segoe UI", cfs(9)), height=22, width=60,
                              fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
                              command=lambda s=sev_key: self._export_dashboard_section(s, is_severity=True)).pack(side="right", padx=(10, 0))
            # Description last, so it is the part that gets cut off on narrow panels, not the button.
            gh_desc.pack(side="left")

            empty_card = None
            if not items:
                empty_card = tk.Frame(self._issues_scroll, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
                empty_inner = tk.Frame(empty_card, bg=C["card"])
                empty_inner.pack(fill="x", padx=14, pady=10)
                tk.Label(empty_inner, text="✓", font=("Segoe UI", fs(10), "bold"), bg=C["card"], fg=C["success"]).pack(side="left", padx=(0, 8))
                tk.Label(empty_inner, text=f"No {title.lower()} detected on audited pages.", font=("Segoe UI", fs(9)), bg=C["card"], fg=C["muted"]).pack(side="left")

            self._issue_group_headers[sev_key] = {
                "header": gh,
                "label": gh_lbl,
                "title": title,
                "sev": sev_key,
                "empty_frame": empty_card
            }

            for itm in items:
                flat_items.append((itm, color, sev_key))

        def _render_item(itm, color, group):
            card = self._create_issue_card(self._issues_scroll, itm, color)
            card.pack_forget()
            self._issue_cards_data.append({
                "frame": card,
                "sev": itm["sev"],
                "group": group,  # the severity heading this card is listed under
                "cat": itm["cat"],
                "text": f"{itm['title']} {itm['cat']} {itm['count']}"
            })

        if not async_chunk:
            for itm, color, group in flat_items:
                _render_item(itm, color, group)
            self._issues_cards_rendered = True
            self._filter_issue_cards()
            if hasattr(self, "_auto_select_first_issue"): self._auto_select_first_issue()
            return

        def _chunk_render(start):
            if not self.winfo_exists():
                return
            end = min(start + 4, len(flat_items))
            for i in range(start, end):
                itm, color, group = flat_items[i]
                _render_item(itm, color, group)
            
            if end < len(flat_items):
                self.after(5, _chunk_render, end)
            else:
                self._issues_cards_rendered = True
                self._filter_issue_cards()
                if hasattr(self, "_auto_select_first_issue"): self._auto_select_first_issue()

        _chunk_render(0)

    def _auto_select_first_issue(self):
        for data in getattr(self, "_issue_cards_data", []):
            frame = data.get("frame")
            if frame and frame.winfo_manager() == "pack":
                if hasattr(frame, "_jump"):
                    frame._jump()
                    return
        # If no issues, clear tree
        tree = getattr(self, "_issues_dashboard_tree", None)
        if tree:
            for child in tree.get_children():
                tree.delete(child)
            if hasattr(self, "_issues_table_title_var"):
                self._issues_table_title_var.set("No issues to display")

    def _update_issues_dashboard(self, async_mode=True, force=False):
        if not hasattr(self, "_issues_scroll"):
            return

        self._drain_ui_events()

        if self._issues_cards_rendered and self._issues_cache_valid and not force:
            return

        if not self.db_engine:
            for widget in self._issues_scroll.winfo_children():
                widget.destroy()
            self._issue_cards_data = []
            self._issue_group_headers = {}
            tk.Label(self._issues_scroll, text="Run a crawl to populate the Issues Dashboard.",
                     font=("Segoe UI", fs(12)), bg=C["bg"], fg=C["muted"]).pack(pady=40)
            self._issues_cards_rendered = False
            self._issues_fetching = False
            tree = getattr(self, "_issues_dashboard_tree", None)
            if tree:
                for child in tree.get_children():
                    tree.delete(child)
                if hasattr(self, "_issues_table_title_var"):
                    self._issues_table_title_var.set("No audit loaded")
            return

        if self._issues_cache_valid and self._issues_data_cache is not None and not force:
            self._render_issues_cards(self._issues_data_cache, async_chunk=async_mode)
            return

        if self._issues_fetching and not force:
            return

        self._issues_token += 1
        cur_token = self._issues_token

        if async_mode:
            self._issues_fetching = True
            if not self._issues_cards_rendered:
                for widget in self._issues_scroll.winfo_children():
                    widget.destroy()
                self._issue_cards_data = []
                self._issue_group_headers = {}
                tk.Label(self._issues_scroll, text="Analyzing crawl issues...",
                         font=("Segoe UI", fs(11)), bg=C["bg"], fg=C["muted"]).pack(pady=40)

            def _worker(token=cur_token):
                try:
                    grouped = self._fetch_issues_data()
                    applied = [False]
                    def _apply():
                        if applied[0]:
                            return
                        try:
                            if not self.winfo_exists():
                                return
                        except Exception:
                            return
                        if token == self._issues_token:
                            applied[0] = True
                            self._issues_fetching = False
                            if grouped is not None:
                                self._issues_data_cache = grouped
                                self._issues_cache_valid = True
                                self._render_issues_cards(grouped, async_chunk=True)
                        elif not self._issues_cache_valid and not self._issues_cards_rendered:
                            self._issues_fetching = False
                    self._run_on_ui_thread(_apply)
                except Exception:
                    self._issues_fetching = False

            threading.Thread(target=_worker, daemon=True).start()
        else:
            self._issues_fetching = True
            try:
                grouped = self._fetch_issues_data()
                if grouped is not None:
                    self._issues_data_cache = grouped
                    self._issues_cache_valid = True
                    self._render_issues_cards(grouped, async_chunk=False)
            finally:
                self._issues_fetching = False


    def _build_dup_frame(self, parent):
        txt = tk.Text(parent, font=("Segoe UI", fs(10)), bg=C["card"],
                      fg=C["text"], relief="flat", wrap="word",
                      state="disabled", padx=20, pady=16, cursor="arrow")
        vsb = ttk.Scrollbar(parent, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)
        txt.tag_configure("head", font=("Segoe UI", fs(12), "bold"), foreground=C["danger"])
        txt.tag_configure("head_w", font=("Segoe UI", fs(12), "bold"), foreground=C["warning"])
        txt.tag_configure("ok", font=("Segoe UI", fs(12), "bold"), foreground=C["success"])
        txt.tag_configure("val", foreground=C["text"])
        txt.tag_configure("url", foreground=C["muted"], lmargin1=10, lmargin2=10)
        txt.tag_configure("div", foreground=C["border"])
        self._dup_text = txt

    def _update_dup_panel(self):
        txt = self._dup_text
        txt.configure(state="normal")
        txt.delete("1.0", "end")

        if not self.db_engine:
            txt.insert("end", "Run a crawl to detect duplicate content.\n")
            txt.configure(state="disabled")
            return
            
        txt.insert("end", "Loading duplicates...\n", "url")
        txt.configure(state="disabled")

        self._dup_token = getattr(self, "_dup_token", 0) + 1
        my_token = self._dup_token

        def _bg_dup():
            dup_t = []
            dup_d = []
            try:
                from boost_it.repositories.page_repository import PageRepository
                repo = PageRepository(self.db_engine)
                dup_t = repo.get_duplicate_titles_summary()
                dup_d = repo.get_duplicate_descriptions_summary()
            except Exception as e:
                import logging
                logging.getLogger(__name__).error("DUP PANEL ERROR: %s", e)
                return

            self._run_on_ui_thread(_render_dup, dup_t, dup_d)

        def _render_dup(dup_t, dup_d):
            if self._dup_token != my_token or self._active != "Duplicates":
                return
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            
            if not dup_t and not dup_d:
                txt.insert("end", "No duplicates found.\n", "ok")
            else:
                if dup_t:
                    txt.insert("end", f"Duplicate Titles - {_plural(len(dup_t), 'group')}\n\n", "head")
                    for title, urls in dup_t:
                        txt.insert("end", f'"{title[:100]}"\n', "val")
                        for u in urls:
                            txt.insert("end", f"  • {u}\n", "url")
                        txt.insert("end", "\n", "div")
                if dup_d:
                    txt.insert("end", f"\nDuplicate Descriptions - {_plural(len(dup_d), 'group')}\n\n", "head_w")
                    for desc, urls in dup_d:
                        txt.insert("end", f'"{desc[:100]}"\n', "val")
                        for u in urls:
                            txt.insert("end", f"  • {u}\n", "url")
                        txt.insert("end", "\n", "div")
            txt.configure(state="disabled")

        import threading
        threading.Thread(target=_bg_dup, daemon=True).start()

    # ── SERVER LOGS VIEWS & ACTIONS ───────────────────────────────────────────

    def _build_server_logs_frame(self, parent):
        container = tk.Frame(parent, bg=C["bg"])
        container.pack(fill="both", expand=True)

        # 1. Action Toolbar Card
        toolbar_card = tk.Frame(container, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        toolbar_card.pack(fill="x", padx=14, pady=(10, 0))

        tb = tk.Frame(toolbar_card, bg=C["card"])
        tb.pack(fill="x", padx=16, pady=10)

        tk.Label(tb, text="Server Access Log Ingestion", font=("Segoe UI", fs(11), "bold"), bg=C["card"], fg=C["text"]).pack(side="left")

        self.log_path_var = tk.StringVar(value="No log file selected")
        path_lbl = tk.Label(tb, textvariable=self.log_path_var, font=("Segoe UI", fs(9)), bg=C["input"], fg=C["muted"], padx=8, pady=4)
        path_lbl.pack(side="left", padx=(14, 10))

        ctk.CTkButton(tb, text="Choose Log File...", font=("Segoe UI", cfs(11), "bold"),
                      fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
                      width=140, height=30, cursor="hand2", command=self._choose_log_file).pack(side="left", padx=(0, 8))

        self.ingest_btn = ctk.CTkButton(tb, text="Ingest & Analyze", font=("Segoe UI", cfs(11), "bold"),
                                        fg_color=C["brand"], text_color="#111114", hover_color=C["brand2"],
                                        width=140, height=30, cursor="hand2", command=self._start_log_ingest)
        self.ingest_btn.pack(side="left", padx=(0, 8))

        ctk.CTkButton(tb, text="Clear Data", font=("Segoe UI", cfs(11)),
                      fg_color=C["card2"], text_color=C["muted"], hover_color="#24242A",
                      width=90, height=30, cursor="hand2", command=self._clear_server_logs).pack(side="left", padx=(0, 8))

        self.mask_ips_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(tb, text="Mask Visitor IPs", variable=self.mask_ips_var,
                        font=("Segoe UI", cfs(10)), text_color=C["text"],
                        checkbox_width=18, checkbox_height=18, border_width=1,
                        fg_color=C["brand"], hover_color=C["brand2"]).pack(side="left", padx=(8, 0))

        # Progress row
        prog_row = tk.Frame(toolbar_card, bg=C["card"])
        prog_row.pack(fill="x", padx=16, pady=(0, 10))
        self.log_prog_bar = ctk.CTkProgressBar(prog_row, height=6, progress_color=C["brand"], fg_color=C["input"])
        self.log_prog_bar.set(0)
        self.log_prog_bar.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.log_prog_lbl = tk.Label(prog_row, text="Ready", font=("Segoe UI", fs(9)), bg=C["card"], fg=C["muted"])
        self.log_prog_lbl.pack(side="right")

        # 2. KPI Metrics Cards
        kpi_frame = tk.Frame(container, bg=C["bg"])
        kpi_frame.pack(fill="x", padx=10, pady=(10, 0))
        self._log_stat_vars = {}

        kpi_defs = [
            ("Total Log Hits", "total_hits", "\uE81C", C["text"]),
            ("Googlebot Hits", "bot_hits", "\uE9F5", C["text"]),
            ("Unique URLs",    "unique_urls", "\uE71B", C["text"]),
            ("Orphan Pages",   "orphan_pages", "\uE7BA", C["text"]),
            ("Bot Errors",     "bot_errors", "\uE711", C["text"]),
        ]
        for col, (label, key, icon, color) in enumerate(kpi_defs):
            kpi_frame.columnconfigure(col, weight=1)
            cf = tk.Frame(kpi_frame, bg=C["bg"])
            cf.grid(row=0, column=col, sticky="nsew", padx=4)
            card = ctk.CTkFrame(cf, fg_color=C["card"], border_width=1, border_color=C["border"], corner_radius=8)
            card.pack(fill="both", expand=True)
            tk.Label(card, text=icon, font=("Segoe MDL2 Assets", 14), bg=C["card"], fg=color).pack(side="left", padx=(12, 8), pady=10)
            vf = tk.Frame(card, bg=C["card"])
            vf.pack(side="left", pady=6)
            var = tk.StringVar(value="0")
            self._log_stat_vars[key] = var
            tk.Label(vf, textvariable=var, font=("Segoe UI", fs(13), "bold"), bg=C["card"], fg=C["text"]).pack(anchor="w")
            tk.Label(vf, text=label, font=("Segoe UI", fs(8)), bg=C["card"], fg=C["muted"]).pack(anchor="w")

        # 3. Sub-View Switcher & Table Container
        table_container = tk.Frame(container, bg=C["bg"])
        table_container.pack(fill="both", expand=True, padx=14, pady=10)

        sub_nav = tk.Frame(table_container, bg=C["bg"])
        sub_nav.pack(fill="x", pady=(0, 6))

        self.log_subview_var = tk.StringVar(value="Orphan Pages")
        self.log_subview_menu = ctk.CTkSegmentedButton(
            sub_nav, values=["Orphan Pages", "Googlebot Hits", "All Log Entries"],
            variable=self.log_subview_var, command=self._on_log_subview_change,
            selected_color="#3F3F46", selected_hover_color="#52525B",
            unselected_color=C["card2"], unselected_hover_color="#303036",
            text_color=C["text"], font=("Segoe UI", cfs(10), "bold")
        )
        self.log_subview_menu.pack(side="left")

        # Subview search and export toolbar
        sub_tools = tk.Frame(sub_nav, bg=C["bg"])
        sub_tools.pack(side="right")

        self.log_search_var = tk.StringVar()
        self._log_search_timer = None
        self._search_entry = ctk.CTkEntry(
            sub_tools, textvariable=self.log_search_var,
            placeholder_text="Filter log entries...", placeholder_text_color="#8B8B95",
            font=("Segoe UI", cfs(10)), height=30, width=220, corner_radius=15,
            border_color=C["border"], fg_color=C["input"], text_color=C["text"]
        )
        self._search_entry.pack(side="left", padx=(0, 8))
        self._search_entry.bind("<KeyRelease>", self._on_log_search_key)
        self._attach_hint(self._search_entry, self.log_search_var, "Filter log entries...")

        ctk.CTkButton(
            sub_tools, text="Export View CSV", font=("Segoe UI", cfs(10), "bold"),
            fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
            height=30, width=120, corner_radius=15, cursor="hand2",
            command=lambda: self._export_csv()
        ).pack(side="left")

        # Tables for each subview
        sub_tree_box = tk.Frame(table_container, bg=C["border"], bd=1)
        sub_tree_box.pack(fill="both", expand=True)

        self._log_sub_frames = {}
        self._log_sub_trees = {}

        self._log_sub_cols = {
            "Orphan Pages": [
                ("Path / URL", "path", 380, "w"),
                ("Bot Hits", "bot_hits", 90, "center"),
                ("Status", "status_code", 70, "center"),
                ("Last Bot Hit", "last_bot_hit", 170, "w"),
                ("Bot Variant", "bot_type", 150, "w"),
            ],
            "Googlebot Hits": [
                ("Timestamp", "timestamp", 160, "w"),
                ("Bot Variant", "bot_name", 140, "w"),
                ("Method", "method", 65, "center"),
                ("Status", "status_code", 65, "center"),
                ("Path / URL", "path", 360, "w"),
                ("IP Address", "ip_address", 130, "w"),
                ("Bytes", "size_bytes", 80, "center"),
            ],
            "All Log Entries": [
                ("Timestamp", "timestamp", 160, "w"),
                ("IP Address", "ip_address", 130, "w"),
                ("Method", "method", 65, "center"),
                ("Status", "status_code", 65, "center"),
                ("Path / URL", "path", 320, "w"),
                ("Bot?", "is_bot", 60, "center"),
                ("Bot Name", "bot_name", 120, "w"),
                ("User Agent", "user_agent", 380, "w"),
            ]
        }

        for sub_name, cols in self._log_sub_cols.items():
            sf = tk.Frame(sub_tree_box, bg=C["card"])
            self._log_sub_frames[sub_name] = sf
            self._log_sub_trees[sub_name] = self._build_tree_frame(sf, cols)

        self._log_sub_frames["Orphan Pages"].place(relx=0, rely=0, relwidth=1, relheight=1)

    def _choose_log_file(self):
        fp = filedialog.askopenfilename(
            title="Select Apache/Nginx Access Log",
            filetypes=[("Log Files", "*.log;*.txt;*.gz"), ("All Files", "*.*")]
        )
        if fp:
            self._selected_log_file = fp
            sz_bytes = os.path.getsize(fp)
            sz_mb = sz_bytes / (1024 * 1024)
            name = os.path.basename(fp)
            self.log_path_var.set(f"{name} ({sz_mb:.1f} MB)")

    def _start_log_ingest(self):
        fp = getattr(self, "_selected_log_file", None)
        if not fp or not os.path.exists(fp):
            messagebox.showwarning("No File", "Please choose a server log file first.")
            return

        if not self.db_engine:
            self.db_engine = DuckDBStorageEngine(os.path.join(os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior'), "audit_session.duckdb"), reset=False)

        self.ingest_btn.configure(state="disabled", text="Ingesting...")
        self.log_prog_bar.set(0)
        self.log_prog_lbl.config(text="Parsing log file with DuckDB...")

        threading.Thread(target=self._log_ingest_worker, args=(fp, self.mask_ips_var.get()), daemon=True).start()

    def _log_ingest_worker(self, filepath, mask_ips=False):
        try:
            repo = LogRepository(self.db_engine)
            stats = repo.ingest_server_logs(filepath, mask_ips)
            self.after(0, self._on_log_ingest_complete, stats)
        except Exception as e:
            self.after(0, self._on_log_ingest_error, str(e))

    def _on_log_ingest_complete(self, stats):
        self.ingest_btn.configure(state="normal", text="Ingest & Analyze")
        self.log_prog_bar.set(1.0)
        self.log_prog_lbl.config(text=f"Ready: {stats['total_hits']:,} lines indexed.")

        for k, v in stats.items():
            if k in self._log_stat_vars:
                self._log_stat_vars[k].set(f"{v:,}")

        self._set_badge("Server Logs", stats.get("orphan_pages", 0))
        self._refresh_log_subview()
        messagebox.showinfo(
            "Ingestion Complete",
            f"Successfully ingested and analyzed {stats['total_hits']:,} server log records into DuckDB.\n\n"
            f"• Googlebot Hits: {stats['bot_hits']:,}\n"
            f"• Unique URLs: {stats['unique_urls']:,}\n"
            f"• Orphan Pages: {stats['orphan_pages']:,}\n"
            f"• Bot Errors: {stats['bot_errors']:,}"
        )

    def _on_log_ingest_error(self, err_msg):
        self.ingest_btn.configure(state="normal", text="Ingest & Analyze")
        self.log_prog_bar.set(0)
        self.log_prog_lbl.config(text="Ingestion failed")
        messagebox.showerror("Log Ingestion Error", "Failed to parse the provided log file. Please ensure it is a valid Apache or Nginx access log.")

    def _clear_server_logs(self):
        if self.db_engine and hasattr(self.db_engine, "clear_server_logs"):
            repo = LogRepository(self.db_engine)
            repo.clear_server_logs()
            for var in self._log_stat_vars.values():
                var.set("0")
            self._set_badge("Server Logs", 0)
            self.log_path_var.set("No log file selected")
            self.log_prog_lbl.config(text="Data cleared.")
            self.log_prog_bar.set(0)
            self._refresh_log_subview()

    def _on_log_subview_change(self, sub_name):
        self.log_subview_var.set(sub_name)
        for name, frame in self._log_sub_frames.items():
            frame.place_forget()
        if sub_name in self._log_sub_frames:
            self._log_sub_frames[sub_name].place(relx=0, rely=0, relwidth=1, relheight=1)
        self._refresh_log_subview()

    def _on_log_search_key(self, event=None):
        if self._log_search_timer:
            self.after_cancel(self._log_search_timer)
        self._log_search_timer = self.after(250, self._refresh_log_subview)

    def _refresh_log_subview(self):
        sub_name = self.log_subview_var.get()
        tree = self._log_sub_trees.get(sub_name)
        if not tree or not self.db_engine:
            return

        self._log_token = getattr(self, "_log_token", 0) + 1
        my_token = self._log_token

        q = self.log_search_var.get().strip().lower()
        sort_col = self._sort_col
        sort_rev = self._sort_rev
        cols = self._log_sub_cols.get(sub_name, [])
        offset = getattr(self, '_offset', 0)

        def _bg_log():
            try:
                from boost_it.repositories.log_repository import LogRepository
                repo = LogRepository(self.db_engine)
                # Note: The LogRepository will check if the tables exist internally if needed,
                # but to be perfectly safe we just let it return [] if they don't.
                rows = repo.fetch_logs_for_subview(sub_name, q, sort_col, sort_rev, cols, 1000, offset)
                self._run_on_ui_thread(_schedule_log_inserts, rows, 0)
            except Exception as e:
                print(f"LOG SUBVIEW QUERY ERROR ({sub_name}): {e}")

        def _schedule_log_inserts(rows, start):
            if self._log_token != my_token or self.log_subview_var.get() != sub_name:
                return
            end = min(start + 50, len(rows))
            cols = self._log_sub_cols.get(sub_name, [])
            for idx in range(start, end):
                r = rows[idx]
                vals = tuple(_fmt(r.get(c[1], "")) for c in cols)
                status = r.get("status_code", 0) or 0
                tag = "err" if status >= 400 else ("alt" if idx % 2 == 0 else "ok")
                tree.insert("", "end", text="☐", values=vals, tags=(tag,))
            
            if end < len(rows):
                self.after(5, _schedule_log_inserts, rows, end)

        def _start_log_search():
            import threading
            threading.Thread(target=_bg_log, daemon=True).start()

        def _chunk_log_delete(items, start):
            if self._log_token != my_token or self.log_subview_var.get() != sub_name:
                return
            end = min(start + 500, len(items))
            if start < end:
                tree.delete(*items[start:end])
            if end < len(items):
                self.after(5, _chunk_log_delete, items, end)
            else:
                _start_log_search()

        children = tree.get_children()
        if children:
            _chunk_log_delete(children, 0)
        else:
            _start_log_search()


    def _show_context_menu(self, event, tree):
        iid = tree.identify_row(event.y)
        if iid:
            tree.selection_set(iid)
            menu = tk.Menu(self, tearoff=0, font=("Segoe UI", fs(9)))

            col = tree.identify_column(event.x)
            vals = tree.item(iid, "values")
            if col:
                col_idx = int(col.replace('#', '')) - 1
                if 0 <= col_idx < len(vals):
                    cell_val = vals[col_idx]
                    menu.add_command(label="Copy Cell Value", command=lambda v=cell_val: self._copy_to_clipboard(v))

            cols = TAB_COLUMNS.get(self._active, [])
            url_vals = []
            for i, (header, _, _, _) in enumerate(cols):
                if i < len(vals) and ("URL" in header or "Redirect" in header or "Canonical" in header):
                    url_vals.append((header, vals[i]))

            if url_vals:
                menu.add_separator()
                for header, u_val in url_vals:
                    if u_val:
                        # We MUST capture the value in the lambda using default arguments (v=u_val)
                        menu.add_command(label=f"Copy {header}", command=lambda v=u_val: self._copy_to_clipboard(v))
                        menu.add_command(label=f"Open {header} in Browser", command=lambda v=u_val: self._open_in_browser(v))

            menu.add_separator()
            menu.add_command(label="View Page Details", command=lambda t=tree: self._open_detail(t))
            
            checked_iids = [child for child in tree.get_children() if tree.item(child, "text") == "☑"]
            if checked_iids:
                menu.add_separator()
                menu.add_command(label=f"Copy {len(checked_iids)} Checked URLs", command=lambda t=tree, iids=checked_iids: self._copy_checked_urls(t, iids))
                menu.add_command(label=f"Export {len(checked_iids)} Checked Rows", command=lambda t=tree, iids=checked_iids: self._export_checked_rows(t, iids))

            menu.tk_popup(event.x_root, event.y_root)

    def _open_in_browser(self, url):
        import webbrowser
        webbrowser.open(url)

    def _copy_to_clipboard(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update() # keep clipboard after window closed
        self.status_var.set("  Copied to clipboard!")
        self.after(2000, lambda: self.status_var.set("  Ready") if self.status_var.get() == "  Copied to clipboard!" else None)

    def _copy_checked_urls(self, tree, iids):
        cols = tree["columns"]
        url_idx = -1
        for i, c in enumerate(cols):
            if c == "url":
                url_idx = i
                break
        urls = []
        for iid in iids:
            vals = tree.item(iid, "values")
            if url_idx != -1 and url_idx < len(vals):
                urls.append(vals[url_idx])
            else:
                urls.append(vals[0])
        self.clipboard_clear()
        self.clipboard_append("\n".join(urls))
        self.update()
        messagebox.showinfo("Copied", f"Copied {_plural(len(urls), 'URL')} to clipboard.")

    def _export_checked_rows(self, tree, iids):
        tab = getattr(self, "_active", "Selected")
        suggested = tab.replace(" ", "_")
        fp = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"{suggested}_Selected.csv",
            title=f"Export Selected Rows ({tab})"
        )
        if not fp: return
        headers = [tree.heading(col)["text"] for col in tree["columns"]]
        rows = [tree.item(iid, "values") for iid in iids]
        export_records_to_csv(fp, headers, rows)
        messagebox.showinfo("Success", f"Exported {_plural(len(rows), 'selected row')} successfully.")

    def _open_detail(self, tree, event=None):
        sel = tree.selection()
        if not sel:
            return
        vals = tree.item(sel[0], "values")
        if not vals:
            return

        tab = self._active
        cols = TAB_COLUMNS.get(tab, [])
        db_cols = [c[1] for c in cols]
        # Prefer the page URL, then the link target, then the source page.
        # The old code used vals[0], which on Internal Links opened the page
        # that *contains* the link instead of the page being linked to.
        url_col = next((c for c in ("url", "target_url", "source_url") if c in db_cols), None)
        idx = db_cols.index(url_col) if url_col in db_cols else 0
        url_val = vals[idx] if idx < len(vals) else vals[0]

        if not self.db_engine:
            return
        
        try:
            from boost_it.repositories.page_repository import PageRepository
            repo = PageRepository(self.db_engine)
            row = repo.get_page_by_url(url_val)
        except Exception as e:
            print("DETAIL QUERY ERROR:", e)
            return

        if not row:
            return

        popup = ctk.CTkToplevel(self)
        popup.title("Page Audit Detail")
        popup.geometry("780x640")
        popup.configure(fg_color=C["bg"])
        popup.grab_set()
        popup.bind("<Escape>", lambda e: popup.destroy())

        hdr = tk.Frame(popup, bg=C["sidebar"], height=58)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="Page Audit Detail",
                 font=("Segoe UI", fs(13), "bold"),
                 bg=C["sidebar"], fg=C["text"]).pack(side="left", padx=20, pady=14)
        tk.Button(hdr, text="✕ Close", font=("Segoe UI", fs(9)),
                  bg=C["sidebar"], fg=C["muted"],
                  activebackground=C["card2"], activeforeground=C["text"],
                  relief="flat", cursor="hand2", bd=0,
                  command=popup.destroy).pack(side="right", padx=16)

        tk.Label(popup, text=url_val, font=("Segoe UI", fs(9)),
                 bg=C["bg"], fg=C["muted"], wraplength=740,
                 justify="left").pack(anchor="w", padx=20, pady=(10, 6))

        n = row.get("issue_count", 0)
        st = "No Issues" if n == 0 else f"{n} Issue{'s' if n!=1 else ''} Found"
        
        bg_col = C["border"] if n == 0 else C["text"]
        fg_col = C["muted"] if n == 0 else C["bg"]
        
        bf = tk.Frame(popup, bg=bg_col)
        bf.pack(anchor="w", padx=20, pady=(0, 8))
        tk.Label(bf, text=st, font=("Segoe UI", fs(9), "bold"),
                 bg=bg_col, fg=fg_col, padx=10, pady=4).pack()

        scroll_frame = ctk.CTkScrollableFrame(
            popup, fg_color=C["card"], corner_radius=8)
        scroll_frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))

        sections = [
            ("Meta", [("Title","title"),("Title Length","title_length"),
                       ("Title Issue","title_issue"),("Meta Description","meta_description"),
                       ("Desc Length","meta_description_length"),("Desc Issue","meta_description_issue")]),
            ("Headings", [("H1 Count","h1_count"),("H1 Text","h1_text"),
                           ("H2 Count","h2_count"),("H3 Count","h3_count"),("Issue","heading_issue")]),
            ("Technical", [("Status Code","status_code"),("Canonical","canonical"),
                            ("Meta Robots","meta_robots"),("Indexable","is_indexable"),("Lang","lang")]),
            ("Open Graph", [("OG Title","og_title"),("OG Desc","og_description"),("OG Image","og_image")]),
            ("Schema", [("Has Schema","has_schema"),("Schema Types","schema_types")]),
            ("Content", [("Word Count","word_count")]),
            ("All Issues", [("Issue Count","issue_count"),("Issues","issues")]),
        ]
        for sec_title, fields in sections:
            sh = tk.Frame(scroll_frame, bg=C["card2"])
            sh.pack(fill="x", pady=(10, 0))
            tk.Label(sh, text=sec_title,
                     font=("Segoe UI", fs(9), "bold"),
                     bg=C["card2"], fg=C["text"],
                     padx=12, pady=5).pack(anchor="w")
            for i, (lbl, key) in enumerate(fields):
                val = row.get(key, "")
                if isinstance(val, bool): val = "Yes" if val else "No"
                val = str(val) if val else "—"
                bg = C["row_alt"] if i % 2 == 0 else C["card"]
                rf = tk.Frame(scroll_frame, bg=bg)
                rf.pack(fill="x")
                tk.Label(rf, text=lbl,
                         font=("Segoe UI", fs(9), "bold"),
                         bg=bg, fg=C["muted"], width=20,
                         anchor="w", padx=12, pady=5).pack(side="left")
                fgv = (C["danger"]
                       if ("issue" in key.lower() and val not in ("—","None","","0"))
                       else C["text"])
                tk.Label(rf, text=val,
                         font=("Segoe UI", fs(9)), bg=bg, fg=fgv,
                         anchor="w", wraplength=500,
                         justify="left", padx=8, pady=5).pack(
                             side="left", fill="x", expand=True)


    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 1: Site Health Score
    # ══════════════════════════════════════════════════════════════════════════

    def _compute_site_stats(self):
        """Single source of truth for every headline number.

        Earlier the score read `self.stat_errors` / `self.stat_warnings`, which
        were filled in by an async badge worker and by per-page UI events. The
        score therefore depended on *when* it was asked — the same crawl scored
        57 in one run and 53 in another. Everything here comes from one query
        statement, so the dashboard, the report and the score cannot disagree.
        """
        stats = {
            "crawl_pages": 0, "html_pages": 0, "broken": 0, "errors": 0,
            "warnings": 0, "notices": 0, "noindex": 0,
            "no_alt_pages": 0, "no_alt_images": 0,
            "scored_errors": 0, "scored_warnings": 0,
        }
        if not self.db_engine:
            return stats
        try:
            with self.db_engine.get_connection() as conn:
                row = conn.execute("""
                    SELECT
                        COUNT(*),
                        COUNT(*) FILTER (WHERE status_code BETWEEN 200 AND 299
                            AND COALESCE(issues, '') NOT LIKE '%Non-HTML resource%'),
                        COUNT(*) FILTER (WHERE status_code >= 400 OR status_code = 0),
                        COUNT(*) FILTER (WHERE status_code >= 400 OR status_code = 0
                            OR COALESCE(issues, '') LIKE '%[Error]%'),
                        COUNT(*) FILTER (WHERE COALESCE(issues, '') LIKE '%[Warning]%'),
                        COUNT(*) FILTER (WHERE COALESCE(issues, '') LIKE '%[Notice]%'),
                        COUNT(*) FILTER (WHERE status_code BETWEEN 200 AND 299
                            AND (LOWER(COALESCE(meta_robots, '')) LIKE '%noindex%'
                                 OR LOWER(COALESCE(x_robots_tag, '')) LIKE '%noindex%')),
                        -- Score population: pages that loaded as HTML, plus broken pages.
                        -- The error/warning counts the score uses are taken from that same
                        -- population, so a share of pages can never exceed 100%.
                        COUNT(*) FILTER (WHERE ((status_code BETWEEN 200 AND 299
                                AND COALESCE(issues, '') NOT LIKE '%Non-HTML resource%')
                                OR status_code >= 400 OR status_code = 0)
                            AND (status_code >= 400 OR status_code = 0
                                OR COALESCE(issues, '') LIKE '%[Error]%')),
                        COUNT(*) FILTER (WHERE ((status_code BETWEEN 200 AND 299
                                AND COALESCE(issues, '') NOT LIKE '%Non-HTML resource%')
                                OR status_code >= 400 OR status_code = 0)
                            AND COALESCE(issues, '') LIKE '%[Warning]%')
                    FROM pages
                """).fetchone()
                if row:
                    (stats["crawl_pages"], stats["html_pages"], stats["broken"],
                     stats["errors"], stats["warnings"], stats["notices"],
                     stats["noindex"], stats["scored_errors"],
                     stats["scored_warnings"]) = [int(v or 0) for v in row]
                try:
                    img = conn.execute(
                        "SELECT COUNT(DISTINCT source_page_id), COUNT(*) "
                        "FROM image_assets WHERE issue = 'Missing Alt'"
                    ).fetchone()
                    if img:
                        stats["no_alt_pages"] = int(img[0] or 0)
                        stats["no_alt_images"] = int(img[1] or 0)
                except Exception:
                    pass
        except Exception:
            stats["crawl_pages"] = self.stat_pages
        return stats

    @staticmethod
    def _score_inputs(stats):
        """Arguments for compute_health_score / score_breakdown.

        Every count is measured over the same population of "scored pages": pages
        that loaded as HTML plus broken pages (4xx/5xx or no response). Redirects
        and non-HTML files are left out of both the counts and the total.

        Before, the total was loaded pages only while "pages with errors" also
        counted broken pages, so a site with 3 of 4 loaded pages in error plus one
        404 scored as if 100% of its pages had errors.

        If no page loaded at all there is nothing to assess: total 0 gives "No Data".
        """
        scored = stats["html_pages"] + stats["broken"] if stats.get("html_pages", 0) > 0 else 0
        return dict(
            errors=stats.get("scored_errors", 0),
            warnings=stats.get("scored_warnings", 0),
            noindex_count=stats.get("noindex", 0),
            no_alt=stats.get("no_alt_images", 0),
            total_pages=scored,
            no_alt_pages=stats.get("no_alt_pages", 0),
        )

    def _set_score_display(self, text="", bg=None, fg="#71717A", caption=""):
        """The one place that sets the Site Score badge and its "Main drag" caption."""
        self._health_score_var.set(text)
        self._health_score_lbl.configure(bg=bg or C["sidebar"], fg=fg)
        if hasattr(self, "_score_caption_var"):
            self._score_caption_var.set(caption)

    def _score_tooltip_text(self):
        """Hover text for the Site Score badge, built from the current score breakdown."""
        shown = (self._health_score_var.get() or "").strip()
        if not shown or not shown.lower().startswith("site score"):
            if shown.lower().startswith("site unreachable"):
                return "None of the pages could be loaded, so there is no score for this audit."
            return ""
        parts = [SCORE_HELP_INTRO]
        top = getattr(self, "_health_breakdown", None) or []
        if top:
            parts.append("Biggest drags on this score:\n" + "\n".join(f"\u2022 {t}" for t in top))
        parts.append("Click to open Issues & Overview.")
        return "\n\n".join(parts)

    def _update_health_score(self):
        """Compute and display the health score badge in the topbar."""
        if not self.db_engine:
            return
        stats = self._compute_site_stats()
        self._site_stats = stats
        self._noindex_count = stats["noindex"]

        inputs = self._score_inputs(stats)
        score, grade, color = compute_health_score(**inputs)
        self._health_score = score
        # Biggest score drags. The tooltip gives each one's share of scored pages; the
        # caption next to the badge names only the biggest.
        try:
            rows = [r for r in score_breakdown(**inputs) if r[1] >= 0.5][:2]
            drag_names = [SCORE_FAMILY_NAMES.get(k, k) for k, _points, _rate in rows]
            self._health_breakdown = [
                f"{SCORE_FAMILY_NAMES.get(k, k).capitalize()}: {rate * 100:.0f}% of scored pages"
                for k, _points, rate in rows]
        except Exception:
            drag_names, self._health_breakdown = [], []

        caption = f"Main drag: {drag_names[0]}" if drag_names else ""
        self._set_score_display(f"  Site Score: {score}/100  {grade}  ", bg=color,
                                fg="#111114" if score >= 50 else "#FFFFFF", caption=caption)

    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 2: Noindex Warning Modal
    # ══════════════════════════════════════════════════════════════════════════

    def _hide_noindex_banner(self):
        banner = getattr(self, "_noindex_banner", None)
        if banner is not None and banner.winfo_manager():
            banner.pack_forget()

    def _check_noindex_alert(self):
        """Show a dismissible banner (not a modal) if indexable-status pages carry a noindex directive.

        Only successful pages count: 404s and redirects are not "noindex" problems.
        """
        if not self.db_engine:
            return
        try:
            with self.db_engine.get_connection() as conn:
                row = conn.execute(
                    "SELECT COUNT(*) FROM pages WHERE status_code BETWEEN 200 AND 299 "
                    "AND (LOWER(COALESCE(meta_robots, '')) LIKE '%noindex%' "
                    "OR LOWER(COALESCE(x_robots_tag, '')) LIKE '%noindex%')"
                ).fetchone()
                count = int(row[0]) if row else 0
        except Exception:
            return

        banner = getattr(self, "_noindex_banner", None)
        if not count or banner is None:
            self._hide_noindex_banner()
            return

        noun = "page is" if count == 1 else "pages are"
        self._noindex_msg_var.set(
            f"{count} {noun} set to noindex and will not appear in Google. "
            "If that is not intentional, remove the noindex tag."
        )
        if not banner.winfo_manager():
            banner.pack(fill="x", padx=16, pady=(12, 0), before=self._tabs_container)

    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 3: HTML Launch Report
    # ══════════════════════════════════════════════════════════════════════════

    def _get_html_report_string(self):
        if not self.db_engine:
            return None, None
            
        from urllib.parse import urlparse
        import datetime

        url_str = _with_scheme(self.url_var.get())
        domain = urlparse(url_str).netloc or url_str
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        stats = self._compute_site_stats()

        score, grade, _ = compute_health_score(**self._score_inputs(stats))

        top_errors, top_warnings = [], []
        noindex_rows = []
        try:
            with self.db_engine.get_connection() as conn:
                # Query the populations directly instead of sampling the first
                # 100 rows by issue_count and hoping some are errors.
                top_errors = conn.execute(
                    "SELECT url, issues FROM pages "
                    "WHERE COALESCE(issues, '') LIKE '%[Error]%' "
                    "ORDER BY issue_count DESC LIMIT 10"
                ).fetchall()
                top_warnings = conn.execute(
                    "SELECT url, issues FROM pages "
                    "WHERE COALESCE(issues, '') LIKE '%[Warning]%' "
                    "AND COALESCE(issues, '') NOT LIKE '%[Error]%' "
                    "ORDER BY issue_count DESC LIMIT 10"
                ).fetchall()
                noindex_rows = conn.execute(
                    "SELECT url FROM pages WHERE is_indexable = FALSE "
                    "AND status_code BETWEEN 200 AND 299 LIMIT 20"
                ).fetchall()
        except Exception:
            pass

        tl_bg = "#10B981" if score >= 80 else ("#F59E0B" if score >= 50 else "#EF4444")
        
        from boost_it.ui.components.settings_dialog import load_settings
        settings = load_settings()
        agency_name = settings.get("agency_name", "")
        agency_logo = settings.get("agency_logo", "")
        logo_src = self._logo_data_uri(agency_logo)

        # Issue-level counts (one row per issue, across all affected URLs)
        issue_rows = []
        try:
            if hasattr(self.db_engine, "get_issue_summary"):
                issue_rows = self.db_engine.get_issue_summary()
        except Exception:
            issue_rows = []

        def _rows_html(rows):
            if not rows:
                return "<div class='empty-state'>\u2713 No issues found in this category. Great job!</div>"
            out = "<table><thead><tr><th>URL</th><th>Issues Identified</th></tr></thead><tbody>"
            for i, (u, iss) in enumerate(rows):
                # Issues are joined with "; " by auditor.audit_page. Split first, then
                # escape each part (escaping first would split inside "&amp;").
                parts = [x.strip() for x in (iss or "").split("; ") if x.strip()]
                iss_bullets = "".join(f"<li>{_report_esc(x)}</li>" for x in parts)
                out += (f"<tr><td>{_report_link(u)}</td>"
                        f"<td><ul class='issue-list'>{iss_bullets}</ul></td></tr>")
            out += "</tbody></table>"
            return out

        def _issue_summary_html():
            if not issue_rows:
                return ("<div class='empty-state'>No issue index for this crawl "
                        "(open the Issues Dashboard once, or re-run the audit).</div>")
            sev_color = {"Error": "#b91c1c", "Warning": "#b45309", "Notice": "#1d4ed8"}
            out = ("<table><thead><tr><th>Severity</th><th>Issue</th>"
                   "<th>Affected URLs</th></tr></thead><tbody>")
            for sev, issue, count in issue_rows[:40]:
                safe_issue = _report_esc(issue)
                out += (f"<tr><td style='color:{sev_color.get(sev, '#334155')};font-weight:600'>"
                        f"{sev}</td><td>{safe_issue}</td><td>{count:,}</td></tr>")
            out += "</tbody></table>"
            if len(issue_rows) > 40:
                out += (f"<p class='muted'>Showing the 40 most widespread of "
                        f"{len(issue_rows)} issue types.</p>")
            return out

        def _noindex_html():
            if not noindex_rows:
                return "<div class='empty-state'>\u2713 No noindex tags blocking search engines.</div>"
            out = "<div class='alert'><strong>\U0001f6a8 The following pages are NOT being indexed:</strong><ul>"
            for (u,) in noindex_rows:
                out += f"<li>{_report_link(u)}</li>"
            out += "</ul></div>"
            return out

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SEO Audit Report \u2014 {_report_esc(domain)}</title>
<style>
:root {{ --bg: #f8fafc; --surface: #ffffff; --text: #0f172a; --muted: #64748b; --border: #e2e8f0; --brand: {tl_bg}; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: -apple-system, 'Segoe UI', system-ui, Roboto, Helvetica, Arial, sans-serif; background: var(--bg); color: var(--text); line-height: 1.6; padding: 40px 20px; }}
.container {{ max-width: 1000px; margin: 0 auto; background: var(--surface); border-radius: 16px; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.05); overflow: hidden; }}
.header {{ padding: 40px; background: #0f172a; color: white; display: flex; justify-content: space-between; align-items: center; border-bottom: 5px solid var(--brand); }}
.header-info h1 {{ font-size: 2rem; font-weight: 800; margin-bottom: 8px; letter-spacing: -0.02em; }}
.header-info p {{ color: #cbd5e1; font-size: 0.95rem; font-weight: 500; }}
.agency-logo {{ max-height: 60px; max-width: 200px; object-fit: contain; background: white; padding: 8px; border-radius: 8px; }}
.score-section {{ padding: 40px; display: flex; gap: 40px; align-items: center; border-bottom: 1px solid var(--border); background: #fdfdfd; }}
.score-circle {{ width: 140px; height: 140px; border-radius: 50%; display: flex; flex-direction: column; justify-content: center; align-items: center; background: var(--brand); color: white; box-shadow: 0 10px 15px -3px rgba(0,0,0,0.1); }}
.score-circle .num {{ font-size: 3rem; font-weight: 800; line-height: 1; }}
.score-circle .grade {{ font-size: 1.1rem; font-weight: 600; opacity: 0.9; margin-top: 4px; }}
.score-text h2 {{ font-size: 1.5rem; margin-bottom: 8px; color: #1e293b; }}
.score-text p {{ color: var(--muted); font-size: 1.05rem; }}
.kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 16px; padding: 40px; border-bottom: 1px solid var(--border); }}
.kpi {{ background: var(--bg); border: 1px solid var(--border); border-radius: 12px; padding: 20px; text-align: center; }}
.kpi .val {{ font-size: 2rem; font-weight: 700; color: #0f172a; margin-bottom: 4px; line-height: 1; }}
.kpi .lbl {{ font-size: 0.8rem; color: var(--muted); text-transform: uppercase; font-weight: 600; letter-spacing: 0.05em; }}
.content-section {{ padding: 40px; }}
.content-section h2 {{ font-size: 1.4rem; color: #0f172a; margin-bottom: 20px; display: flex; align-items: center; gap: 8px; }}
.content-section h2::before {{ content: ''; display: block; width: 4px; height: 24px; background: var(--brand); border-radius: 2px; }}
table {{ width: 100%; border-collapse: collapse; margin-bottom: 40px; background: white; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }}
th {{ text-align: left; padding: 14px 16px; background: #f1f5f9; color: #334155; font-weight: 600; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.05em; border-bottom: 2px solid var(--border); }}
td {{ padding: 14px 16px; border-bottom: 1px solid var(--border); font-size: 0.9rem; vertical-align: top; }}
tr:last-child td {{ border-bottom: none; }}
a {{ color: #2563eb; text-decoration: none; word-break: break-all; font-family: 'Cascadia Mono', monospace; font-size: 0.85rem; font-weight: 500; }}
a:hover {{ text-decoration: underline; }}
.issue-list {{ margin: 0; padding-left: 16px; color: #b91c1c; font-weight: 500; }}
.issue-list li {{ margin-bottom: 4px; }}
.empty-state {{ padding: 20px; background: #ecfdf5; border: 1px solid #a7f3d0; color: #065f46; border-radius: 8px; font-weight: 500; margin-bottom: 40px; }}
.alert {{ background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 20px; margin-bottom: 40px; }}
.alert strong {{ color: #991b1b; display: block; margin-bottom: 12px; font-size: 1.05rem; }}
.alert ul {{ padding-left: 24px; }}
.alert li {{ margin-bottom: 6px; }}
footer {{ padding: 30px; text-align: center; color: var(--muted); font-size: 0.9rem; border-top: 1px solid var(--border); background: #f8fafc; }}
.muted {{ color: var(--muted); font-size: 0.9rem; }}
/* Print / PDF: keep colours, avoid splitting rows, drop the shadow and page padding */
@page {{ size: A4; margin: 14mm; }}
@media print {{
  body {{ background: #fff; padding: 0; }}
  .container {{ box-shadow: none; border-radius: 0; max-width: 100%; }}
  .header {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .score-circle, .kpi, th {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  tr, .kpi, .alert {{ page-break-inside: avoid; }}
  .content-section h2 {{ page-break-after: avoid; }}
  a {{ color: #1d4ed8; }}
}}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <div class="header-info">
      <h1>Technical SEO Audit</h1>
      <p>{_report_esc(domain)} &bull; {now}</p>
    </div>
    {f"<img src='{logo_src}' class='agency-logo' alt='Logo'>" if logo_src else ""}
  </div>
  
  <div class="score-section">
    <div class="score-circle">
      <div class="num">{score}</div>
      <div class="grade">{grade}</div>
    </div>
    <div class="score-text">
      <h2>Overall Site Health</h2>
      <p>This score is the share of indexable pages affected by each issue family, weighted by severity:
      errors 45%, warnings 25%, noindex 20%, missing alt text 10%.
      {("<br><strong>Biggest contributors:</strong> " + " &middot; ".join(self._health_breakdown)) if getattr(self, "_health_breakdown", None) else ""}
      Focus on the largest contributor first.</p>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi"><div class="val">{stats['crawl_pages']}</div><div class="lbl">Pages Crawled</div></div>
    <div class="kpi"><div class="val" style="color:#ef4444">{stats['errors']}</div><div class="lbl">Pages With Errors</div></div>
    <div class="kpi"><div class="val" style="color:#f59e0b">{stats['warnings']}</div><div class="lbl">Pages With Warnings</div></div>
    <div class="kpi"><div class="val">{stats['notices']}</div><div class="lbl">Pages With Notices</div></div>
    <div class="kpi"><div class="val" style="color:#ef4444">{stats['broken']}</div><div class="lbl">Broken Pages</div></div>
    <div class="kpi"><div class="val">{stats['no_alt_images']}</div><div class="lbl">Images Missing Alt</div></div>
  </div>

  <div class="content-section">
    <h2>Issues by Type</h2>
    {_issue_summary_html()}

    <h2>Indexability Blocks</h2>
    {_noindex_html()}

    <h2>Top Critical Errors</h2>
    {_rows_html(top_errors)}

    <h2>Top Warnings</h2>
    {_rows_html(top_warnings)}
  </div>

  <footer>
    Generated by <strong>{_report_esc(agency_name or "Boost It Junior")}</strong> &middot; Boost It Junior v{__version__} &middot; {now}
  </footer>
</div>
</body>
</html>"""
        return html, domain

    def _generate_sitemap(self):
        """Write sitemap.xml from the current crawl."""
        from tkinter import filedialog, messagebox
        if not self.db_engine:
            messagebox.showinfo("Sitemap", "Run a crawl first.")
            return
        try:
            fp = filedialog.asksaveasfilename(
                defaultextension=".xml",
                filetypes=[("XML sitemap", "*.xml"), ("All files", "*.*")],
                initialfile="sitemap.xml",
                title="Save XML Sitemap",
            )
            if not fp:
                return
            from exporter import export_sitemap
            count = export_sitemap(self.db_engine, fp)
            if count == 0:
                messagebox.showwarning(
                    "Sitemap",
                    "No URLs qualified.\n\nOnly 2xx, indexable, self-canonical HTML pages "
                    "that are not orphaned are included.")
            else:
                messagebox.showinfo("Sitemap", f"Wrote {_plural(count, 'URL')} to\n{fp}")
            self.status_var.set(f"  Sitemap saved: {fp} ({_plural(count, 'URL')})")
        except Exception as e:
            messagebox.showerror("Sitemap Error", f"Could not write the sitemap:\n{e}")

    @staticmethod
    def _find_chromium():
        """Locate Edge or Chrome for headless PDF printing (both ship on Windows)."""
        candidates = []
        for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if not base:
                continue
            candidates += [
                os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
            ]
        candidates.append(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
        candidates.append(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        for path in candidates:
            if path and os.path.exists(path):
                return path
        return None

    def _generate_pdf_report(self):
        """Render the HTML report to PDF with headless Edge/Chrome."""
        from tkinter import filedialog, messagebox, webbrowser
        import subprocess
        import tempfile

        html, domain = self._get_html_report_string()
        if not html:
            messagebox.showinfo("Report", "No audit data to report. Run a crawl first.")
            return

        browser = self._find_chromium()
        try:
            fp = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                filetypes=[("PDF document", "*.pdf"), ("All files", "*.*")],
                initialfile=f"SEO_Report_{_safe_filename(domain)}.pdf",
                title="Save SEO Audit Report as PDF",
            )
        except Exception:
            fp = None
        if not fp:
            return

        if not browser:
            tmp_html = os.path.join(tempfile.gettempdir(), "bij_report.html")
            with open(tmp_html, "w", encoding="utf-8") as fh:
                fh.write(html)
            webbrowser.open(f"file:///{tmp_html.replace(chr(92), '/')}")
            messagebox.showinfo(
                "PDF",
                "Neither Microsoft Edge nor Google Chrome was found, so the report was "
                "opened in your browser instead.\n\nUse Ctrl+P and choose 'Save as PDF'.")
            return

        tmp_html = os.path.join(tempfile.gettempdir(), f"bij_report_{os.getpid()}.html")
        try:
            with open(tmp_html, "w", encoding="utf-8") as fh:
                fh.write(html)
            src = "file:///" + tmp_html.replace("\\", "/")
            base_cmd = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={fp}", src]
            result = subprocess.run(base_cmd, capture_output=True, timeout=180)
            if not os.path.exists(fp) or os.path.getsize(fp) == 0:
                # Older Chromium builds lack --no-pdf-header-footer
                result = subprocess.run(
                    [browser, "--headless", "--disable-gpu", f"--print-to-pdf={fp}", src],
                    capture_output=True, timeout=180)
            if os.path.exists(fp) and os.path.getsize(fp) > 0:
                self.status_var.set(f"  PDF report saved: {fp}")
                messagebox.showinfo("PDF", f"Saved:\n{fp}")
            else:
                detail = (result.stderr or b"").decode("utf-8", "ignore")[:400]
                raise RuntimeError(detail or "the browser produced no output")
        except Exception as e:
            messagebox.showerror("PDF Error", f"Could not render the PDF:\n{e}")
        finally:
            try:
                os.remove(tmp_html)
            except Exception:
                pass

    def _show_about(self):
        from tkinter import messagebox
        from boost_it import __version__
        messagebox.showinfo(
            "About Boost It Junior",
            f"Boost It Junior — Desktop SEO Audit Tool\n"
            f"Version {__version__}\n\n"
            f"Local, unmetered crawling. Data stays on this machine.\n"
            f"Python · DuckDB · curl_cffi · Tkinter\n\n"
            f"Settings: {os.path.join(os.environ.get('LOCALAPPDATA', '~'), 'BoostItJunior', 'settings.json')}\n"
            f"Saved crawls: {os.path.join(os.environ.get('LOCALAPPDATA', '~'), 'BoostItJunior', 'SavedAudits')}",
        )

    @staticmethod
    def _logo_data_uri(source: str) -> str:
        """Inline an agency logo so the report renders offline.

        Local files are read directly; remote URLs are fetched with a short
        timeout and a 2 MB cap. Anything that fails is simply omitted — a report
        that renders without a logo beats one that renders with a broken image.
        """
        import base64
        import mimetypes

        src = (source or "").strip()
        if not src:
            return ""
        try:
            if src.lower().startswith(("http://", "https://")):
                import requests as _pyrequests
                resp = _pyrequests.get(src, timeout=5, stream=True)
                if not resp.ok:
                    return ""
                data = resp.raw.read(2 * 1024 * 1024 + 1, decode_content=True)
                if len(data) > 2 * 1024 * 1024:
                    return ""
                mime = resp.headers.get("Content-Type", "image/png").split(";")[0]
            else:
                if not os.path.exists(src):
                    return ""
                if os.path.getsize(src) > 2 * 1024 * 1024:
                    return ""
                with open(src, "rb") as fh:
                    data = fh.read()
                mime = mimetypes.guess_type(src)[0] or "image/png"
            return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
        except Exception:
            return ""

    def _generate_html_report(self):
        """Generate a self-contained HTML audit report and open it in the browser."""
        import webbrowser
        from tkinter import messagebox, filedialog
        html, domain = self._get_html_report_string()
        if not html:
            messagebox.showinfo("Report", "No audit data to report. Run a crawl first.")
            return

        try:
            fp = filedialog.asksaveasfilename(
                defaultextension=".html",
                filetypes=[("HTML Report", "*.html"), ("All files", "*.*")],
                initialfile=f"SEO_Report_{_safe_filename(domain)}.html",
                title="Save SEO Audit Report",
            )
            if not fp:
                return
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(html)
            webbrowser.open(f"file:///{fp.replace(chr(92), '/')}")
            self.status_var.set(f"  Report saved: {fp}")
        except Exception as e:
            messagebox.showerror("Report Error", f"Could not save report:\n{e}")

    def _share_with_client(self):
        """Generate HTML report, zip it, and ask user where to save."""
        import zipfile
        import os
        from tkinter import messagebox, filedialog
        html, domain = self._get_html_report_string()
        if not html:
            messagebox.showinfo("Report", "No audit data to report. Run a crawl first.")
            return

        try:
            fp = filedialog.asksaveasfilename(
                defaultextension=".zip",
                filetypes=[("ZIP Archive", "*.zip"), ("All files", "*.*")],
                initialfile=f"SEO_Audit_{_safe_filename(domain)}.zip",
                title="Save Client Delivery ZIP",
            )
            if not fp:
                return
            
            html_filename = f"SEO_Audit_{_safe_filename(domain)}.html"
            with zipfile.ZipFile(fp, 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(html_filename, html.encode('utf-8'))
                
            self.status_var.set(f"  Client Zip saved: {fp}")
            messagebox.showinfo("Success", f"Client ZIP created successfully!\n\nSaved to:\n{fp}\n\nSend this ZIP file to your client.")
        except Exception as e:
            messagebox.showerror("Zip Error", f"Could not create client ZIP:\n{e}")

    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 4: Quick Scan Mode════════════════════════════════════════════════════════
    # FEATURE 4: Quick Scan Mode
    # ══════════════════════════════════════════════════════════════════════════

    def _quick_scan(self):
        """Pre-set limit=50, depth=2 and launch a fast pre-launch scan."""
        # Remember the user's real limits and put them back when the crawl ends,
        # otherwise the next "full" scan silently runs at 50 pages / depth 2.
        self._pre_quick_scan_pages = self.max_pages_var.get()
        self._pre_quick_scan_depth = self.max_depth_var.get()
        self.max_pages_var.set("50")
        self.max_depth_var.set("2")
        self._is_quick_scan = True
        self.prog_label.config(text="Quick Scan Mode — top 50 pages", fg="#F59E0B")
        self._start_crawl()

    def _abort_quick_scan(self):
        """A quick scan that never started must not leave Pages=50 / Depth=2 behind."""
        if getattr(self, "_is_quick_scan", False):
            self._restore_quick_scan_limits()
            self._is_quick_scan = False
            self.prog_label.config(text="Ready", fg=C["muted"])

    def _restore_quick_scan_limits(self):
        """Undo _quick_scan's temporary limit override."""
        pages = getattr(self, "_pre_quick_scan_pages", None)
        depth = getattr(self, "_pre_quick_scan_depth", None)
        if pages:
            self.max_pages_var.set(pages)
        if depth:
            self.max_depth_var.set(depth)
        self._pre_quick_scan_pages = None
        self._pre_quick_scan_depth = None



    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 5: Pre-Launch Checklist
    # ══════════════════════════════════════════════════════════════════════════

    def _build_prelaunch_frame(self, parent):
        """Build the Pre-Launch Checklist view (static scaffold, populated by _refresh_prelaunch_checklist)."""
        self._prelaunch_parent = parent

        # Header
        header = tk.Frame(parent, bg=C["card"], pady=0)
        header.pack(fill="x", padx=24, pady=(20, 0))
        tk.Label(header, text="\U0001f680  Pre-Launch SEO Checklist",
                 font=("Segoe UI", fs(15), "bold"), bg=C["card"], fg=C["text"]).pack(side="left")
        self._prelaunch_verdict_var = tk.StringVar(value="")
        self._prelaunch_verdict_lbl = tk.Label(
            header, textvariable=self._prelaunch_verdict_var,
            font=("Segoe UI", fs(11), "bold"), bg=C["card"], fg="#22C55E",
            padx=12, pady=4
        )
        self._prelaunch_verdict_lbl.pack(side="right")

        tk.Label(parent,
                 text="Run a scan first. This checklist grades your site against the most critical pre-launch SEO requirements.",
                 font=("Segoe UI", fs(9)), bg=C["card"], fg=C["muted"]).pack(anchor="w", padx=24, pady=(4, 12))

        tk.Frame(parent, bg=C["border"], height=1).pack(fill="x", padx=24)

        # Scrollable checklist area
        scroll_frame = ctk.CTkScrollableFrame(
            parent, fg_color=C["card"], bg_color=C["card"],
            scrollbar_button_color="#27272A",
            scrollbar_button_hover_color="#3F3F46",
            corner_radius=0
        )
        scroll_frame.pack(fill="both", expand=True, padx=0, pady=0)
        self._prelaunch_scroll = scroll_frame

        # Placeholder message until scan is run
        self._prelaunch_empty_lbl = tk.Label(
            scroll_frame, text="No audit data yet.\nRun a Full Scan or Quick Scan first, then come back here.",
            font=("Segoe UI", fs(12)), bg=C["card"], fg=C["muted"], justify="center"
        )
        self._prelaunch_empty_lbl.pack(pady=60)

    def _refresh_prelaunch_checklist(self):
        """Compute all checklist items from the database and re-render the checklist."""
        if not self.db_engine:
            return

        # Clear existing checklist cards
        for w in self._prelaunch_scroll.winfo_children():
            w.destroy()

        try:
            with self.db_engine.get_connection() as conn:
                total = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 0
                if total == 0:
                    tk.Label(self._prelaunch_scroll,
                             text="No audit data yet.\nRun a Full Scan or Quick Scan first, then come back here.",
                             font=("Segoe UI", fs(12)), bg=C["card"], fg=C["muted"], justify="center").pack(pady=60)
                    self._prelaunch_verdict_var.set("")
                    return

                # Non-HTML resources (PDF, images, the linked .exe) are 200 OK but
                # have no title/description/H1/canonical by definition. Counting
                # them made a clean 99/100 crawl read "NOT READY — 4 critical".
                HTML_ONLY = ("status_code = 200 AND COALESCE(issues, '') "
                             "NOT LIKE '%Non-HTML resource%'")

                # Title checks
                try:
                    missing_title = conn.execute(
                        f"SELECT COUNT(*) FROM pages WHERE (title IS NULL OR title = '') AND {HTML_ONLY}"
                    ).fetchone()[0] or 0
                except Exception:
                    missing_title = 0
                try:
                    dup_title_q = conn.execute("SELECT COUNT(*) FROM (SELECT LOWER(TRIM(title)) as t FROM pages WHERE title IS NOT NULL AND title != '' GROUP BY LOWER(TRIM(title)) HAVING COUNT(*) > 1)").fetchone()[0] or 0
                except Exception:
                    dup_title_q = 0

                # Meta description
                try:
                    missing_desc = conn.execute(
                        f"SELECT COUNT(*) FROM pages WHERE (meta_description IS NULL OR meta_description = '') AND {HTML_ONLY}"
                    ).fetchone()[0] or 0
                except Exception:
                    missing_desc = 0

                # Noindex
                try:
                    noindex_count = conn.execute("SELECT COUNT(*) FROM pages WHERE is_indexable = FALSE AND status_code = 200").fetchone()[0] or 0
                except Exception:
                    noindex_count = 0

                # Broken links
                broken_links = conn.execute("SELECT COUNT(*) FROM pages WHERE status_code >= 400").fetchone()[0] or 0

                # H1
                try:
                    missing_h1 = conn.execute(
                        f"SELECT COUNT(*) FROM pages WHERE h1_count = 0 AND {HTML_ONLY}"
                    ).fetchone()[0] or 0
                except Exception:
                    missing_h1 = 0

                # Images missing alt — read the image table, not a pages column
                # that does not exist (the old query raised, was swallowed, and
                # reported 0 on every site).
                try:
                    missing_alt = conn.execute(
                        "SELECT COUNT(DISTINCT source_page_id) FROM image_assets "
                        "WHERE issue = 'Missing Alt'"
                    ).fetchone()[0] or 0
                except Exception:
                    missing_alt = 0

                # Canonical
                try:
                    missing_canon = conn.execute(
                        f"SELECT COUNT(*) FROM pages WHERE (canonical IS NULL OR canonical = '') AND {HTML_ONLY}"
                    ).fetchone()[0] or 0
                except Exception:
                    missing_canon = 0

                # Redirect chains & hreflang
                try:
                    redirect_chains = conn.execute("SELECT COUNT(*) FROM pages WHERE issues LIKE '%Redirect chain%'").fetchone()[0] or 0
                except Exception:
                    redirect_chains = 0
                try:
                    hreflang_errors = conn.execute("SELECT COUNT(*) FROM pages WHERE issues LIKE '%hreflang%'").fetchone()[0] or 0
                except Exception:
                    hreflang_errors = 0

                # Orphans (populated by calculate_orphans during finalisation)
                try:
                    orphan_pages = conn.execute(
                        "SELECT COUNT(*) FROM pages WHERE issues LIKE '%[Orphan]%'"
                    ).fetchone()[0] or 0
                except Exception:
                    orphan_pages = 0

        except Exception as e:
            tk.Label(self._prelaunch_scroll, text=f"Error reading data:\n{e}",
                     font=("Segoe UI", fs(10)), bg=C["card"], fg=C["danger"]).pack(pady=30)
            return

        # Define checklist items: (category, label, detail, is_pass)
        checks = [
            ("Critical",   "No Broken Links (4xx/5xx)",         f"{_plural(broken_links, 'broken page')} found",      broken_links == 0),
            ("Critical",   "No Noindex on Public Pages",         f"{_plural(noindex_count, 'page')} blocked from index", noindex_count == 0),
            ("Critical",   "All Pages Have a Title Tag",         f"{_plural(missing_title, 'page')} missing a title",    missing_title == 0),
            ("Critical",   "No Duplicate Title Tags",            f"{_plural(dup_title_q, 'duplicate title')}",         dup_title_q == 0),
            ("Important",  "All Pages Have Meta Description",    f"{_plural(missing_desc, 'page')} missing a description", missing_desc == 0),
            ("Important",  "All Pages Have an H1 Tag",           f"{_plural(missing_h1, 'page')} missing an H1",          missing_h1 == 0),
            ("Important",  "All Images Have Alt Text",           f"{_plural(missing_alt, 'page')} with images missing alt text", missing_alt == 0),
            ("Important",  "No Redirect Chains",                 f"{_plural(redirect_chains, 'redirect chain')} detected", redirect_chains == 0),
            ("Important",  "No Orphan Pages",                    f"{_plural(orphan_pages, 'page')} with no internal links", orphan_pages == 0),
            ("Advisory",   "All Pages Have Canonical Tags",      f"{_plural(missing_canon, 'page')} missing a canonical", missing_canon == 0),
            ("Advisory",   "No Hreflang Errors",                 f"{_plural(hreflang_errors, 'hreflang error')} found", hreflang_errors == 0),
        ]

        passes = sum(1 for _, _, _, ok in checks if ok)
        total_checks = len(checks)
        pct = int(passes / total_checks * 100)

        # Verdict banner
        if pct == 100:
            verdict = "\u2705  READY TO LAUNCH"
            verdict_color = "#22C55E"
        elif pct >= 70:
            verdict = f"\u26a0\ufe0f  ALMOST READY \u2014 {_plural(total_checks - passes, 'check')} to fix"
            verdict_color = "#F59E0B"
        else:
            verdict = f"\U0001f6ab  NOT READY \u2014 {_plural(total_checks - passes, 'check')} failed"
            verdict_color = C["danger"]

        self._prelaunch_verdict_var.set(verdict)
        self._prelaunch_verdict_lbl.configure(fg=verdict_color)

        # Score row
        prog_frame = tk.Frame(self._prelaunch_scroll, bg=C["card"])
        prog_frame.pack(fill="x", padx=24, pady=(16, 4))
        tk.Label(prog_frame, text=f"Score: {pct}% ({passes}/{total_checks} checks passed)",
                 font=("Segoe UI", fs(10), "bold"), bg=C["card"], fg=C["text"]).pack(anchor="w")
        bar_bg = tk.Frame(prog_frame, bg=C["border"], height=8)
        bar_bg.pack(fill="x", pady=(6, 0))
        bar_color = "#22C55E" if pct == 100 else ("#F59E0B" if pct >= 70 else C["danger"])
        bar_fill = tk.Frame(bar_bg, bg=bar_color, height=8)
        bar_fill.place(relx=0, rely=0, relwidth=pct / 100, height=8)

        tk.Frame(self._prelaunch_scroll, bg=C["border"], height=1).pack(fill="x", padx=24, pady=(12, 4))

        # Render check cards
        cat_colors = {"Critical": C["danger"], "Important": C["warning"], "Advisory": C["info"]}
        current_cat = None
        for cat, label, detail, is_pass in checks:
            if cat != current_cat:
                current_cat = cat
                tk.Label(self._prelaunch_scroll, text=f"  {cat.upper()}",
                         font=("Segoe UI", fs(8), "bold"), bg=C["card"],
                         fg=cat_colors.get(cat, C["muted"])).pack(anchor="w", padx=24, pady=(14, 2))

            border_color = "#22C55E" if is_pass else cat_colors.get(cat, C["border"])
            card = tk.Frame(self._prelaunch_scroll, bg=C["card2"],
                            highlightthickness=1, highlightbackground=border_color)
            card.pack(fill="x", padx=24, pady=3)

            status_icon = "\u2705" if is_pass else "\u274c"
            status_color = "#22C55E" if is_pass else cat_colors.get(cat, C["muted"])

            tk.Label(card, text=status_icon, font=("Segoe UI", fs(14)),
                     bg=C["card2"], fg=status_color, padx=10, pady=10).pack(side="left")
            text_col = tk.Frame(card, bg=C["card2"])
            text_col.pack(side="left", fill="x", expand=True, pady=8)
            tk.Label(text_col, text=label, font=("Segoe UI", fs(10), "bold"),
                     bg=C["card2"], fg=C["text"], anchor="w").pack(anchor="w")
            if not is_pass:
                tk.Label(text_col, text=detail, font=("Segoe UI", fs(9)),
                         bg=C["card2"], fg=status_color, anchor="w").pack(anchor="w")

        tk.Frame(self._prelaunch_scroll, bg=C["card"], height=20).pack()



    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 6: Compare Environments
    # ══════════════════════════════════════════════════════════════════════════

    def _build_compare_frame(self, parent):
        """Build the Staging vs Live comparison view."""
        header = tk.Frame(parent, bg=C["card"], pady=0)
        header.pack(fill="x", padx=24, pady=(20, 0))
        tk.Label(header, text="\U0001f504  Compare Environments (Staging vs Live)",
                 font=("Segoe UI", fs(15), "bold"), bg=C["card"], fg=C["text"]).pack(side="left")

        tk.Label(parent,
                 text="Crawl your Staging site first. Then, load a saved crawl (.seospider) of your Live site to see what changed.",
                 font=("Segoe UI", fs(9)), bg=C["card"], fg=C["muted"]).pack(anchor="w", padx=24, pady=(4, 12))

        controls = tk.Frame(parent, bg=C["card"])
        controls.pack(fill="x", padx=24, pady=(0, 12))
        
        self._compare_btn = ctk.CTkButton(
            controls, text="\U0001f4c2 Load Saved Live Scan", font=("Segoe UI", cfs(10), "bold"),
            fg_color=C["brand"], text_color="#111114", hover_color=C["brand2"],
            corner_radius=6, command=self._run_comparison
        )
        self._compare_btn.pack(side="left")
        
        self._compare_status_var = tk.StringVar(value="")
        tk.Label(controls, textvariable=self._compare_status_var, font=("Segoe UI", fs(9)), bg=C["card"], fg=C["text"]).pack(side="left", padx=12)

        tk.Frame(parent, bg=C["border"], height=1).pack(fill="x", padx=24)

        # Container for the results tree
        self._compare_results_frame = tk.Frame(parent, bg=C["card"])
        self._compare_results_frame.pack(fill="both", expand=True, padx=24, pady=16)
        
        # Build Treeview for Diff
        from tkinter import ttk
        columns = ("path", "change_type", "live_val", "staging_val")
        self._compare_tree = ttk.Treeview(self._compare_results_frame, columns=columns, show="headings", selectmode="browse",
                                          style="T.Treeview")   # dark table style, like every other table
        HeadingTooltip(self._compare_tree, COLUMN_HELP)
        
        self._compare_tree.heading("path", text="URL Path")
        self._compare_tree.heading("change_type", text="Change Type")
        self._compare_tree.heading("live_val", text="Live (Old)")
        self._compare_tree.heading("staging_val", text="Staging (New)")
        
        self._compare_tree.column("path", width=300, anchor="w")
        self._compare_tree.column("change_type", width=120, anchor="w")
        self._compare_tree.column("live_val", width=250, anchor="w")
        self._compare_tree.column("staging_val", width=250, anchor="w")
        
        sb = ttk.Scrollbar(self._compare_results_frame, orient="vertical", command=self._compare_tree.yview)
        self._compare_tree.configure(yscrollcommand=sb.set)
        
        self._compare_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        
        self._compare_tree.tag_configure("error", foreground="#EF4444")
        self._compare_tree.tag_configure("warning", foreground="#F59E0B")
        self._compare_tree.tag_configure("notice", foreground="#60A5FA")

    def _run_comparison(self):
        from tkinter import filedialog, messagebox

        if not self.db_engine:
            messagebox.showinfo("Compare", "Run a crawl on the staging site first.")
            return

        fp = filedialog.askopenfilename(
            title="Select Live Scan",
            filetypes=[("SEO Spider Scan", "*.seospider")],
            initialdir=os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'SavedAudits')
        )
        if not fp:
            return

        self._compare_status_var.set(f"Comparing against: {os.path.basename(fp)}…")
        for item in self._compare_tree.get_children():
            self._compare_tree.delete(item)

        def _worker():
            rows = []
            error = None
            conn = self.db_engine.get_connection()
            try:
                safe_path = fp.replace("'", "''")
                conn.execute(f"ATTACH '{safe_path}' AS live (READ_ONLY)")
                # FULL OUTER JOIN so promoted (new) and deleted (removed) URLs
                # show up. An inner join silently hid both, which are the two
                # outcomes a staging -> live comparison exists to catch.
                query = """
                WITH s AS (
                    SELECT
                        url,
                        regexp_replace(regexp_replace(url, '^https?://', ''), '^[^/]+', '') as path,
                        status_code, title, meta_description, is_indexable, canonical
                    FROM pages
                ),
                l AS (
                    SELECT
                        url,
                        regexp_replace(regexp_replace(url, '^https?://', ''), '^[^/]+', '') as path,
                        status_code, title, meta_description, is_indexable, canonical
                    FROM live.pages
                )
                SELECT
                    COALESCE(s.path, l.path) AS path,
                    l.status_code AS live_status, s.status_code AS staging_status,
                    l.title AS live_title, s.title AS staging_title,
                    l.meta_description AS live_desc, s.meta_description AS staging_desc,
                    l.is_indexable AS live_idx, s.is_indexable AS staging_idx,
                    l.canonical AS live_canonical, s.canonical AS staging_canonical,
                    (l.path IS NULL) AS is_new,
                    (s.path IS NULL) AS is_removed
                FROM s
                FULL OUTER JOIN l ON s.path = l.path
                WHERE s.path IS NULL OR l.path IS NULL
                   OR COALESCE(s.status_code, -1) != COALESCE(l.status_code, -1)
                   OR COALESCE(s.title, '') != COALESCE(l.title, '')
                   OR COALESCE(s.meta_description, '') != COALESCE(l.meta_description, '')
                   OR COALESCE(s.is_indexable, TRUE) != COALESCE(l.is_indexable, TRUE)
                   OR COALESCE(s.canonical, '') != COALESCE(l.canonical, '')
                ORDER BY path
                """
                rows = conn.execute(query).fetchall()
            except Exception as exc:
                error = exc
            finally:
                try:
                    conn.execute("DETACH live")
                except Exception:
                    pass

            self._run_on_ui_thread(self._render_comparison, rows, error, os.path.basename(fp))

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def _render_comparison(self, diffs, error, source_name):
        from tkinter import messagebox

        if error is not None:
            self._compare_status_var.set("")
            messagebox.showerror(
                "Compare Error",
                f"Failed to compare environments:\n{error}\n\n"
                "The file must be an unmodified .seospider saved by this app."
            )
            return

        counts = {"new": 0, "removed": 0, "changed": 0}
        if not diffs:
            self._compare_tree.insert("", "end", values=("No differences found!", "", "", ""), tags=("notice",))
            self._compare_status_var.set(f"Compared with {source_name}: no differences")
            return

        for row in diffs:
            (path, l_stat, s_stat, l_tit, s_tit, l_desc, s_desc,
             l_idx, s_idx, l_canon, s_canon, is_new, is_removed) = row
            path = path or "/"
            l_tit, s_tit = l_tit or "", s_tit or ""
            l_desc, s_desc = l_desc or "", s_desc or ""

            if is_new:
                counts["new"] += 1
                self._compare_tree.insert("", "end", values=(path, "New page", "—", "exists"), tags=("warning",))
                continue
            if is_removed:
                counts["removed"] += 1
                self._compare_tree.insert("", "end", values=(path, "Removed page", "exists", "—"), tags=("error",))
                continue

            counts["changed"] += 1
            if l_stat != s_stat:
                tag = "error" if str(s_stat).startswith(('4', '5')) else "warning"
                self._compare_tree.insert("", "end", values=(path, "Status Code", l_stat, s_stat), tags=(tag,))
            if l_idx != s_idx:
                tag = "error" if not s_idx else "notice"
                self._compare_tree.insert("", "end", values=(path, "Indexability", "Indexable" if l_idx else "Noindex", "Indexable" if s_idx else "Noindex"), tags=(tag,))
            if l_tit != s_tit:
                tag = "warning" if not s_tit else "notice"
                self._compare_tree.insert("", "end", values=(path, "Title", l_tit[:60], s_tit[:60]), tags=(tag,))
            if l_desc != s_desc:
                tag = "warning" if not s_desc else "notice"
                self._compare_tree.insert("", "end", values=(path, "Meta Desc", l_desc[:60], s_desc[:60]), tags=(tag,))
            if (l_canon or "") != (s_canon or ""):
                self._compare_tree.insert("", "end", values=(path, "Canonical", (l_canon or "")[:60], (s_canon or "")[:60]), tags=("warning",))

        self._compare_status_var.set(
            f"vs {source_name}: {counts['new']} new, {counts['removed']} removed, {counts['changed']} changed"
        )


if __name__ == "__main__":
    app = App()
    app.mainloop()


