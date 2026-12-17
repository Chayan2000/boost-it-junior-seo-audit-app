import tkinter as tk
import customtkinter as ctk
import json
import os
from boost_it.ui.fonts import fs, cfs

SETTINGS_FILE = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'settings.json')

C = {
    "bg": "#09090B",
    "sidebar": "#09090B",
    "card": "#18181B",
    "card2": "#27272A",
    "border": "#27272A",
    "text": "#FAFAFA",
    "muted": "#A1A1AA",
    "brand": "#EAB308",
    "brand2": "#CA8A04",
    "danger": "#EF4444",
    "success": "#22C55E",
    "input": "#18181B"
}

DEFAULTS = {
    "concurrency": 5,
    "crawl_delay": 0.0,
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 BoostItJunior/2.0",
    "regex_ignore": "",
    "js_rendering": False,
    "agency_name": "",
    "agency_logo": "",
    "client_name": "",
    "hide_report_credit": False,
    "verify_ssl": True,
    "request_timeout": 10,
    "respect_nofollow": False,
    "fetch_image_sizes": False,
    # Gated staging / authenticated crawls
    "basic_auth_user": "",
    "basic_auth_pass": "",
    "cookie_header": "",
    "custom_headers": "",
    "proxy_url": "",
    "per_host_concurrency": 0,
    "check_external_links": False,
}


def load_settings():
    settings = dict(DEFAULTS)
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                settings.update(json.load(f))
    except Exception:
        pass
    return settings


def save_settings(data):
    try:
        os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
        with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _label(parent, text, bold=False, muted=False, size=10):
    return tk.Label(parent, text=text, font=("Segoe UI", fs(size), "bold" if bold else "normal"),
                    bg=C["bg"], fg=C["muted"] if muted else C["text"], anchor="w")


def _entry(parent, variable, width=None, mono=False):
    kwargs = dict(textvariable=variable, font=("Cascadia Mono" if mono else "Segoe UI", cfs(9)),
                  fg_color=C["input"], text_color=C["text"], border_color=C["border"],
                  height=28)
    if width:
        kwargs["width"] = width
    return ctk.CTkEntry(parent, **kwargs)


class SettingsDialog(ctk.CTkToplevel):
    def __init__(self, parent, apply_callback=None):
        super().__init__(parent)
        self.title("Crawler Settings")
        self.configure(fg_color=C["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.apply_callback = apply_callback
        self.current_settings = load_settings()

        self._build_ui()
        self._center()

    def _center(self):
        self.update_idletasks()
        width = max(560, self.winfo_reqwidth())
        height = min(self.winfo_reqheight() + 8, max(480, self.winfo_screenheight() - 120))
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}')

    # ── layout ────────────────────────────────────────────────────────────────
    def _build_ui(self):
        outer = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        outer.pack(fill="both", expand=True, padx=16, pady=16)

        buttons = tk.Frame(outer, bg=C["bg"])
        buttons.pack(fill="x", side="bottom", pady=(12, 0))
        ctk.CTkButton(buttons, text="Save Settings", font=("Segoe UI", cfs(10), "bold"),
                      fg_color=C["brand"], text_color="#111114", hover_color=C["brand2"],
                      command=self._save_and_close).pack(side="right")
        ctk.CTkButton(buttons, text="Cancel", font=("Segoe UI", cfs(10)),
                      fg_color=C["card2"], text_color=C["text"], hover_color=C["border"],
                      command=self.destroy).pack(side="right", padx=10)

        tabs = ctk.CTkTabview(outer, fg_color=C["bg"], segmented_button_fg_color=C["card2"],
                              segmented_button_selected_color=C["brand"],
                              segmented_button_selected_hover_color=C["brand2"],
                              text_color=C["text"])
        tabs.pack(fill="both", expand=True)
        crawl_tab = tabs.add("Crawl")
        net_tab = tabs.add("Network")
        report_tab = tabs.add("Report")
        licence_tab = tabs.add("Licence")
        try:  # CTkTabview has no font option; size its tab buttons like the rest of the UI
            tabs._segmented_button.configure(font=("Segoe UI", cfs(10), "bold"))
        except Exception:
            pass

        self._build_crawl_tab(crawl_tab)
        self._build_network_tab(net_tab)
        self._build_report_tab(report_tab)
        self._build_licence_tab(licence_tab)

    def _build_crawl_tab(self, parent):
        parent.configure(fg_color=C["bg"])

        row = tk.Frame(parent, bg=C["bg"])
        row.pack(fill="x", pady=(8, 4))
        _label(row, "Concurrency (threads)").pack(side="left")
        self.concurrency_var = tk.StringVar(value=str(self.current_settings["concurrency"]))
        tk.Label(row, textvariable=self.concurrency_var, font=("Cascadia Mono", fs(9)),
                 bg=C["bg"], fg=C["brand"], width=3).pack(side="right")
        ctk.CTkSlider(row, from_=1, to=15, number_of_steps=14,
                      command=lambda v: self.concurrency_var.set(str(int(v))),
                      progress_color=C["brand"], button_color=C["brand2"]).pack(
            side="right", fill="x", expand=True, padx=(10, 6))

        row = tk.Frame(parent, bg=C["bg"])
        row.pack(fill="x", pady=4)
        _label(row, "Crawl delay (seconds)").pack(side="left")
        self.delay_var = tk.StringVar(value=str(self.current_settings["crawl_delay"]))
        tk.Label(row, textvariable=self.delay_var, font=("Cascadia Mono", fs(9)),
                 bg=C["bg"], fg=C["brand"], width=4).pack(side="right")
        ctk.CTkSlider(row, from_=0, to=5, number_of_steps=10,
                      command=lambda v: self.delay_var.set(f"{v:.1f}"),
                      progress_color=C["brand"], button_color=C["brand2"]).pack(
            side="right", fill="x", expand=True, padx=(10, 6))

        _label(parent, "User-Agent").pack(anchor="w", pady=(10, 2))
        self.ua_var = tk.StringVar(value=self.current_settings.get("user_agent", DEFAULTS["user_agent"]))
        ua_options = [
            DEFAULTS["user_agent"],
            "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
            "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
        ]
        ctk.CTkComboBox(parent, variable=self.ua_var, values=ua_options,
                        font=("Cascadia Mono", cfs(9)), dropdown_font=("Cascadia Mono", cfs(9)),
                        fg_color=C["input"], text_color=C["text"], border_color=C["border"],
                        button_color=C["card2"]).pack(fill="x")

        _label(parent, "Exclude URLs matching regex").pack(anchor="w", pady=(10, 2))
        self.regex_var = tk.StringVar(value=self.current_settings["regex_ignore"])
        _entry(parent, self.regex_var, mono=True).pack(fill="x")
        _label(parent, "e.g. /wp-admin/|\\?preview=  (one Python regex, use | for several)",
               muted=True, size=8).pack(anchor="w", pady=(2, 0))

        self.js_render_var = tk.BooleanVar(value=self.current_settings.get("js_rendering", False))
        ctk.CTkCheckBox(parent, text="Enable JS rendering (Playwright — slow, needs Chromium)",
                        variable=self.js_render_var, font=("Segoe UI", cfs(10)), text_color=C["text"],
                        fg_color=C["brand"], hover_color=C["brand2"]).pack(fill="x", pady=(12, 2))

        self.image_sizes_var = tk.BooleanVar(value=self.current_settings.get("fetch_image_sizes", False))
        ctk.CTkCheckBox(parent, text="Measure image file sizes (one HEAD request per image — slow)",
                        variable=self.image_sizes_var, font=("Segoe UI", cfs(10)), text_color=C["text"],
                        fg_color=C["brand"], hover_color=C["brand2"]).pack(fill="x", pady=2)

        self.nofollow_var = tk.BooleanVar(value=self.current_settings.get("respect_nofollow", False))
        ctk.CTkCheckBox(parent, text="Respect nofollow (don't crawl rel=nofollow links)",
                        variable=self.nofollow_var, font=("Segoe UI", cfs(10)), text_color=C["text"],
                        fg_color=C["brand"], hover_color=C["brand2"]).pack(fill="x", pady=2)

        self.ext_links_var = tk.BooleanVar(value=self.current_settings.get("check_external_links", False))
        ctk.CTkCheckBox(parent, text="Check external links after the crawl (up to 500, slower)",
                        variable=self.ext_links_var, font=("Segoe UI", cfs(10)), text_color=C["text"],
                        fg_color=C["brand"], hover_color=C["brand2"]).pack(fill="x", pady=2)

    def _build_network_tab(self, parent):
        parent.configure(fg_color=C["bg"])

        row = tk.Frame(parent, bg=C["bg"])
        row.pack(fill="x", pady=(8, 6))
        _label(row, "Request timeout (s)").pack(side="left")
        self.timeout_var = tk.StringVar(value=str(self.current_settings.get("request_timeout", 10)))
        _entry(row, self.timeout_var, width=60, mono=True).pack(side="right")

        row = tk.Frame(parent, bg=C["bg"])
        row.pack(fill="x", pady=(0, 6))
        _label(row, "Requests per host at once").pack(side="left")
        self.per_host_var = tk.StringVar(value=str(self.current_settings.get("per_host_concurrency", 0)))
        _entry(row, self.per_host_var, width=60, mono=True).pack(side="right")
        _label(parent, "0 = no per-host limit (global concurrency only)", muted=True, size=8).pack(anchor="w")

        self.verify_ssl_var = tk.BooleanVar(value=bool(self.current_settings.get("verify_ssl", True)))
        ctk.CTkCheckBox(parent, text="Verify SSL certificates (untick for self-signed staging)",
                        variable=self.verify_ssl_var, font=("Segoe UI", cfs(10)), text_color=C["text"],
                        fg_color=C["brand"], hover_color=C["brand2"]).pack(fill="x", pady=(10, 8))

        _label(parent, "HTTP basic auth — username").pack(anchor="w", pady=(2, 2))
        self.auth_user_var = tk.StringVar(value=self.current_settings.get("basic_auth_user", ""))
        _entry(parent, self.auth_user_var).pack(fill="x")

        _label(parent, "HTTP basic auth — password").pack(anchor="w", pady=(8, 2))
        self.auth_pass_var = tk.StringVar(value=self.current_settings.get("basic_auth_pass", ""))
        _entry(parent, self.auth_pass_var).pack(fill="x")
        _label(parent, "Stored in %LOCALAPPDATA%\\BoostItJunior\\settings.json (plain text)",
               muted=True, size=8).pack(anchor="w", pady=(2, 0))

        _label(parent, "Cookie header").pack(anchor="w", pady=(10, 2))
        self.cookie_var = tk.StringVar(value=self.current_settings.get("cookie_header", ""))
        _entry(parent, self.cookie_var, mono=True).pack(fill="x")

        _label(parent, "Extra headers (one Name: Value per line)").pack(anchor="w", pady=(10, 2))
        self.headers_box = ctk.CTkTextbox(parent, height=64, font=("Cascadia Mono", cfs(9)),
                                          fg_color=C["input"], text_color=C["text"],
                                          border_color=C["border"], border_width=1)
        self.headers_box.pack(fill="x")
        self.headers_box.insert("1.0", self.current_settings.get("custom_headers", "") or "")

        _label(parent, "Proxy URL (http://host:port)").pack(anchor="w", pady=(10, 2))
        self.proxy_var = tk.StringVar(value=self.current_settings.get("proxy_url", ""))
        _entry(parent, self.proxy_var, mono=True).pack(fill="x")

    def _build_licence_tab(self, parent):
        parent.configure(fg_color=C["bg"])
        from boost_it.ui.components.licence_panel import LicencePanel

        def _changed(status):
            cb = getattr(self.master, "_refresh_licence_badge", None)
            if cb:
                cb(status)

        LicencePanel(parent, on_change=_changed).pack(fill="x", anchor="n")

    def _build_report_tab(self, parent):
        parent.configure(fg_color=C["bg"])

        _label(parent, "Agency name (white-label)").pack(anchor="w", pady=(8, 2))
        self.agency_name_var = tk.StringVar(value=self.current_settings.get("agency_name", ""))
        _entry(parent, self.agency_name_var).pack(fill="x")

        _label(parent, "Agency logo URL (https://… or file path)").pack(anchor="w", pady=(10, 2))
        self.agency_logo_var = tk.StringVar(value=self.current_settings.get("agency_logo", ""))
        _entry(parent, self.agency_logo_var).pack(fill="x")

        _label(parent,
               "The logo is embedded in the HTML report as a data URI so the file still\n"
               "renders offline when you email it to a client.",
               muted=True, size=8).pack(anchor="w", pady=(10, 0))

        _label(parent, "Prepared for (client name)").pack(anchor="w", pady=(14, 2))
        self.client_name_var = tk.StringVar(value=self.current_settings.get("client_name", ""))
        _entry(parent, self.client_name_var).pack(fill="x")
        _label(parent, "Shown on the report header and the PDF cover. Change it for each client.",
               muted=True, size=8).pack(anchor="w", pady=(2, 0))

        self.hide_credit_var = tk.BooleanVar(value=self.current_settings.get("hide_report_credit", False))
        ctk.CTkCheckBox(parent, text="Hide the \"Boost It Junior\" credit in the report footer",
                        variable=self.hide_credit_var, font=("Segoe UI", cfs(10)), text_color=C["text"],
                        fg_color=C["brand"], hover_color=C["brand2"]).pack(fill="x", pady=(12, 2))

    # ── persistence ───────────────────────────────────────────────────────────
    def _save_and_close(self):
        try:
            timeout = max(1, int(float(self.timeout_var.get())))
        except (TypeError, ValueError):
            timeout = 10
        try:
            per_host = max(0, int(float(self.per_host_var.get())))
        except (TypeError, ValueError):
            per_host = 0

        new_settings = dict(self.current_settings)
        new_settings.update({
            "concurrency": int(float(self.concurrency_var.get())),
            "crawl_delay": float(self.delay_var.get()),
            "user_agent": self.ua_var.get().strip(),
            "regex_ignore": self.regex_var.get().strip(),
            "js_rendering": self.js_render_var.get(),
            "fetch_image_sizes": bool(self.image_sizes_var.get()),
            "respect_nofollow": bool(self.nofollow_var.get()),
            "check_external_links": bool(self.ext_links_var.get()),
            "agency_name": self.agency_name_var.get().strip(),
            "agency_logo": self.agency_logo_var.get().strip(),
            "client_name": self.client_name_var.get().strip(),
            "hide_report_credit": bool(self.hide_credit_var.get()),
            "verify_ssl": bool(self.verify_ssl_var.get()),
            "request_timeout": timeout,
            "basic_auth_user": self.auth_user_var.get().strip(),
            "basic_auth_pass": self.auth_pass_var.get(),
            "cookie_header": self.cookie_var.get().strip(),
            "custom_headers": self.headers_box.get("1.0", "end-1c").strip(),
            "proxy_url": self.proxy_var.get().strip(),
            "per_host_concurrency": per_host,
        })
        save_settings(new_settings)
        if self.apply_callback:
            self.apply_callback(new_settings)
        self.destroy()
