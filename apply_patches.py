import re

def apply_patches(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Add import if not exists
    if "compute_health_score" not in content:
        content = re.sub(
            r'(import threading\n)',
            r'\1from boost_it.domain.health_score import compute_health_score\n',
            content
        )

    # 2. Add state vars
    if "self._health_score =" not in content:
        content = re.sub(
            r'(self\._active = None\n)',
            r'\1        self._health_score = 0\n        self._noindex_count = 0\n        self._is_quick_scan = False\n',
            content
        )

    # 3. Add health score label to topbar
    if "Health Score Badge" not in content:
        content = re.sub(
            r'(self\._topbar_duration_var = tk\.StringVar\(value=""\)\n\s*tk\.Label\(topbar, textvariable=self\._topbar_duration_var.*?\)\.pack\(side="right"\)\n)',
            r'\1\n        # ── Health Score Badge (right side of topbar) ─────────────────────────\n        self._health_score_var = tk.StringVar(value="")\n        self._health_score_lbl = tk.Label(topbar, textvariable=self._health_score_var, font=("Cascadia Mono", 9, "bold"), bg=C["sidebar"], fg="#71717A", padx=12, pady=6, cursor="hand2")\n        self._health_score_lbl.pack(side="right", padx=(0, 4))\n        self._health_score_lbl.bind("<Button-1>", lambda e: self._select_tab("Issues Dashboard"))\n',
            content,
            flags=re.DOTALL
        )

    # 4. Add Quick Scan btn
    if "⚡ Quick Scan" not in content:
        content = re.sub(
            r'(self\.start_btn\.pack\(side="left", padx=\(0, 8\)\)\n)',
            r'\1        # ── Quick Scan Button (Feature 4) ─────────────────────────────────────\n        self.quick_scan_btn = ctk.CTkButton(crawl_inner, text="⚡ Quick Scan", font=("Segoe UI", 9, "bold"), fg_color="#1C1C24", text_color="#F59E0B", hover_color="#27272A", corner_radius=7, width=108, height=36, cursor="hand2", command=self._quick_scan)\n        self.quick_scan_btn.pack(side="left", padx=(0, 8))\n',
            content
        )

    # 5. Add Generate Report btn & fix sidebar layout
    if "📊 Generate Report" not in content:
        find_sidebar = r'        # Bottom export button.*?nav_frame\.pack\(side="left", fill="both", expand=True\)'
        replace_sidebar = """        # ── SIDEBAR LAYOUT: column of 3 — nav (top, expands), export, report, divider ──
        # Inner column frame so side="left" nav_frame doesn't fight with bottom-pinned buttons
        sidebar_col = tk.Frame(sidebar, bg=C["sidebar"])
        sidebar_col.pack(fill="both", expand=True)

        # Bottom divider + buttons (packed BEFORE nav so they stay pinned at bottom)
        tk.Frame(sidebar_col, bg=C["border"], height=1).pack(fill="x", side="bottom")
        self._report_btn_sidebar = ctk.CTkButton(
            sidebar_col, text="📊 Generate Report",
            font=("Segoe UI", 9, "bold"),
            fg_color="#1C1C24", text_color="#60A5FA", hover_color="#27272A",
            corner_radius=6, cursor="hand2", command=self._generate_html_report,
            state="disabled"
        )
        self._report_btn_sidebar.pack(fill="x", side="bottom", padx=10, pady=(4, 6))
        self._export_btn_sidebar = ctk.CTkButton(
            sidebar_col, text="Export Audit Report",
            font=("Segoe UI", 10, "bold"),
            fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
            corner_radius=6, cursor="hand2", command=self._export_csv)
        self._export_btn_sidebar.pack(fill="x", side="bottom", padx=10, pady=(4, 2))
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
        nav_frame.pack(fill="both", expand=True)"""
        content = re.sub(find_sidebar, replace_sidebar, content, flags=re.DOTALL)

    # 6. _start_crawl state
    if "self.quick_scan_btn.configure(state=\"disabled\")" not in content:
        content = re.sub(
            r'(self\.start_btn\.configure\(state="disabled".*?\)\n)',
            r'\1        self.quick_scan_btn.configure(state="disabled")\n',
            content
        )
        content = re.sub(
            r'(self\._export_btn_sidebar\.configure\(state="disabled".*?\)\n)',
            r'\1        self._report_btn_sidebar.configure(state="disabled")\n',
            content
        )
        content = re.sub(
            r'(self\.clear_btn\.configure\(state="disabled".*?\)\n)',
            r'\1        # Clear health score badge\n        self._health_score_var.set("")\n        self._health_score_lbl.configure(bg=C["sidebar"], fg="#71717A")\n',
            content
        )

    # 7. _finish and _on_flushed
    if "self.quick_scan_btn.configure(state=\"normal\")" not in content:
        content = re.sub(
            r'(self\.start_btn\.configure\(state="normal".*?\)\n)',
            r'\1        self.quick_scan_btn.configure(state="normal")\n',
            content
        )
    if "self._report_btn_sidebar.configure(state=\"normal\")" not in content:
        content = re.sub(
            r'(self\._export_btn_sidebar\.configure\(state="normal".*?\)\n)',
            r'\1        self._report_btn_sidebar.configure(state="normal")  # Enable Generate Report\n',
            content
        )
    if "self._update_health_score()" not in content:
        content = re.sub(
            r'(self\._update_issues_dashboard\(async_mode=True, force=True\)\n)',
            r'\1            # ── Feature 1: Compute & display Site Health Score ─────────────────\n            self._update_health_score()\n            # ── Feature 2: Noindex Warning (only on fresh crawl, not on load) ──\n            if not stopped and not getattr(self, "_is_quick_scan", False):\n                self.after(800, self._check_noindex_alert)\n            elif not stopped:\n                self.after(800, self._check_noindex_alert)\n            self._is_quick_scan = False\n',
            content
        )

    # 8. _clear_audit
    if "self._health_score_var.set(\"\")" not in content:
        content = re.sub(
            r'(hover_color="#24242A"\)\n)',
            r'\1        # Reset health score badge\n        self._health_score_var.set("")\n        self._health_score_lbl.configure(bg=C["sidebar"], fg="#71717A")\n',
            content
        )
        
    # 9. _do_load_audit
    if "self._report_btn_sidebar.configure(state=\"normal\")\n" not in content:
         content = re.sub(
            r'(self\.status_var\.set\(f"  Audit loaded successfully."\)\n)',
            r'\1            # Compute health score for loaded audit\n            self.after(1200, self._update_health_score)\n            # Enable report button\n            self._report_btn_sidebar.configure(state="normal")\n',
            content
        )

    # 10. add 4 methods at end
    if "def _update_health_score(" not in content:
        new_methods = """

    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 1: Site Health Score
    # ══════════════════════════════════════════════════════════════════════════

    def _update_health_score(self):
        \"\"\"Compute and display the health score badge in the topbar.\"\"\"
        if not self.db_engine:
            return
        try:
            with self.db_engine.get_connection() as conn:
                total = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 0
                noindex = conn.execute(
                    "SELECT COUNT(*) FROM pages WHERE is_indexable = FALSE"
                ).fetchone()[0] or 0
        except Exception:
            total = getattr(self, 'stat_pages', 1)
            noindex = 0

        self._noindex_count = noindex

        score, grade, color = compute_health_score(
            errors=getattr(self, 'stat_errors', 0),
            warnings=getattr(self, 'stat_warnings', 0),
            noindex_count=noindex,
            no_alt=getattr(self, 'stat_no_alt', 0),
            total_pages=max(total, getattr(self, 'stat_pages', 1), 1),
        )
        self._health_score = score

        label = f"  Site Score: {score}/100  {grade}  "
        self._health_score_var.set(label)
        self._health_score_lbl.configure(
            bg=color,
            fg="#111114" if score >= 50 else "#FFFFFF",
        )

    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 2: Noindex Warning Modal
    # ══════════════════════════════════════════════════════════════════════════

    def _check_noindex_alert(self):
        \"\"\"Show a warning modal if any pages are set to noindex.\"\"\"
        if not self.db_engine:
            return
        try:
            with self.db_engine.get_connection() as conn:
                rows = conn.execute(
                    "SELECT url FROM pages WHERE is_indexable = FALSE LIMIT 50"
                ).fetchall()
        except Exception:
            return

        if not rows:
            return

        count = len(rows)
        urls = [r[0] for r in rows]

        modal = ctk.CTkToplevel(self)
        modal.title("Noindex Warning")
        modal.geometry("680x480")
        modal.configure(fg_color=C["bg"])
        modal.grab_set()
        modal.lift()
        modal.focus_force()
        modal.bind("<Escape>", lambda e: modal.destroy())

        hdr = tk.Frame(modal, bg="#7F1D1D", height=72)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(
            hdr,
            text=f"🚨  {count} page{'s' if count != 1 else ''} are NOT being indexed by Google!",
            font=("Segoe UI", 13, "bold"),
            bg="#7F1D1D", fg="#FEF2F2",
        ).pack(side="left", padx=20, pady=18)

        sub = tk.Frame(modal, bg=C["card"])
        sub.pack(fill="x")
        tk.Label(
            sub,
            text=(
                "These pages have a noindex directive. Google will not rank or include them "
                "in search results. If this is not intentional, remove the noindex tag immediately."
            ),
            font=("Segoe UI", 10),
            bg=C["card"], fg=C["muted"],
            wraplength=620, justify="left",
        ).pack(padx=20, pady=12, anchor="w")

        list_frame = ctk.CTkScrollableFrame(modal, fg_color=C["card2"], corner_radius=6)
        list_frame.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        for i, url in enumerate(urls):
            row_bg = C["card"] if i % 2 == 0 else C["card2"]
            rf = tk.Frame(list_frame, bg=row_bg)
            rf.pack(fill="x")
            tk.Label(
                rf, text=url,
                font=("Cascadia Mono", 8), bg=row_bg, fg="#FCA5A5",
                anchor="w", padx=10, pady=6,
            ).pack(fill="x")

        if count == 50:
            tk.Label(
                modal, text="... and possibly more (showing first 50)",
                font=("Segoe UI", 8), bg=C["bg"], fg=C["muted"],
            ).pack()

        btn_bar = tk.Frame(modal, bg=C["bg"])
        btn_bar.pack(fill="x", pady=12)

        def _go_technical():
            modal.destroy()
            self._select_tab("Technical")

        ctk.CTkButton(
            btn_bar, text="View in Technical Tab", font=("Segoe UI", 10, "bold"),
            fg_color="#991B1B", text_color="#FEF2F2", hover_color="#7F1D1D",
            corner_radius=7, height=38, width=190, command=_go_technical,
        ).pack(side="left", padx=(20, 8))

        ctk.CTkButton(
            btn_bar, text="Dismiss", font=("Segoe UI", 10),
            fg_color=C["card2"], text_color=C["text"], hover_color="#3F3F46",
            corner_radius=7, height=38, width=100, command=modal.destroy,
        ).pack(side="left")

    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 3: HTML Launch Report
    # ══════════════════════════════════════════════════════════════════════════

    def _generate_html_report(self):
        \"\"\"Generate a self-contained HTML audit report and open it in the browser.\"\"\"
        if not self.db_engine:
            messagebox.showinfo("Report", "No audit data to report. Run a crawl first.")
            return

        from urllib.parse import urlparse
        import datetime, webbrowser
        from tkinter import filedialog, messagebox

        url_str = self.url_var.get().strip()
        if not url_str.startswith("http"):
            url_str = "https://" + url_str
        domain = urlparse(url_str).netloc or url_str
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        score, grade, _ = compute_health_score(
            errors=getattr(self, 'stat_errors', 0),
            warnings=getattr(self, 'stat_warnings', 0),
            noindex_count=getattr(self, "_noindex_count", 0),
            no_alt=getattr(self, 'stat_no_alt', 0),
            total_pages=max(getattr(self, 'stat_pages', 1), 1),
        )

        top_errors, top_warnings = [], []
        noindex_rows = []
        try:
            with self.db_engine.get_connection() as conn:
                raw = conn.execute(
                    "SELECT url, issues FROM pages WHERE issues IS NOT NULL AND issues != '' "
                    "ORDER BY issue_count DESC LIMIT 100"
                ).fetchall()
                for url_r, issues_r in raw:
                    if issues_r and "[Error]" in issues_r and len(top_errors) < 10:
                        top_errors.append((url_r, issues_r))
                    elif issues_r and "[Warning]" in issues_r and len(top_warnings) < 10:
                        top_warnings.append((url_r, issues_r))
                noindex_rows = conn.execute(
                    "SELECT url FROM pages WHERE is_indexable = FALSE LIMIT 20"
                ).fetchall()
        except Exception:
            pass

        tl_bg = "#16A34A" if score >= 80 else ("#D97706" if score >= 50 else "#DC2626")

        def _rows_html(rows):
            if not rows:
                return "<p style='color:#6B7280;font-style:italic;'>None found &#10003;</p>"
            out = "<table><thead><tr><th>URL</th><th>Issues</th></tr></thead><tbody>"
            for i, (u, iss) in enumerate(rows):
                bg = "#1a1a22" if i % 2 == 0 else "#111118"
                iss_clean = (iss or "").replace("<", "&lt;").replace(">", "&gt;")
                out += f"<tr style='background:{bg}'><td><code>{u}</code></td><td>{iss_clean}</td></tr>"
            out += "</tbody></table>"
            return out

        def _noindex_html():
            if not noindex_rows:
                return "<p style='color:#16A34A;'>&#10003; No noindex issues detected.</p>"
            out = "<div class='alert'><strong>🚨 The following pages are NOT being indexed:</strong><ul>"
            for (u,) in noindex_rows:
                out += f"<li><code>{u}</code></li>"
            out += "</ul></div>"
            return out

        html = f\"\"\"<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SEO Audit Report — {domain}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:'Segoe UI',system-ui,sans-serif;background:#09090b;color:#f4f4f5;padding:32px;line-height:1.6}}
h1{{font-size:1.8rem;font-weight:700;margin-bottom:4px}}
h2{{font-size:1.1rem;font-weight:600;margin:28px 0 10px;border-bottom:1px solid #27272a;padding-bottom:6px}}
.meta{{color:#71717a;font-size:.85rem;margin-bottom:28px}}
.score-box{{display:inline-block;background:{tl_bg};color:#fff;font-size:2.4rem;font-weight:800;padding:16px 36px;border-radius:12px;margin-bottom:28px}}
.score-box small{{font-size:1rem;font-weight:400;display:block}}
.kpi-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin-bottom:28px}}
.kpi{{background:#18181b;border:1px solid #27272a;border-radius:8px;padding:14px 18px}}
.kpi .val{{font-size:1.8rem;font-weight:700}}
.kpi .lbl{{font-size:.75rem;color:#71717a;text-transform:uppercase;letter-spacing:.05em}}
table{{width:100%;border-collapse:collapse;font-size:.82rem;margin-bottom:12px}}
th{{text-align:left;padding:8px 10px;background:#18181b;color:#a1a1aa;font-weight:600}}
td{{padding:7px 10px;vertical-align:top;word-break:break-all}}
code{{font-family:'Cascadia Mono',monospace;color:#93C5FD;font-size:.8rem}}
.alert{{background:#450a0a;border:1px solid #991b1b;border-radius:8px;padding:16px;margin-bottom:16px}}
.alert ul{{margin-top:8px;padding-left:20px}}
.alert li{{margin-bottom:4px}}
footer{{margin-top:40px;color:#3f3f46;font-size:.78rem;text-align:center}}
</style>
</head>
<body>
<h1>SEO Audit Report</h1>
<p class="meta">Domain: <strong>{domain}</strong> &nbsp;&middot;&nbsp; Generated: {now} &nbsp;&middot;&nbsp; Powered by Boost It Junior</p>
<div class="score-box">{score}/100<small>Site Health Score &mdash; {grade}</small></div>
<div class="kpi-grid">
  <div class="kpi"><div class="val">{getattr(self,'stat_pages',0)}</div><div class="lbl">Pages Crawled</div></div>
  <div class="kpi"><div class="val" style="color:#EF4444">{getattr(self,'stat_errors',0)}</div><div class="lbl">Errors</div></div>
  <div class="kpi"><div class="val" style="color:#F59E0B">{getattr(self,'stat_warnings',0)}</div><div class="lbl">Warnings</div></div>
  <div class="kpi"><div class="val">{getattr(self,'stat_notices',0)}</div><div class="lbl">Notices</div></div>
  <div class="kpi"><div class="val" style="color:#EF4444">{getattr(self,'stat_broken',0)}</div><div class="lbl">Broken Links</div></div>
  <div class="kpi"><div class="val">{getattr(self,'stat_no_alt',0)}</div><div class="lbl">Missing Alt Text</div></div>
  <div class="kpi"><div class="val" style="color:#EF4444">{getattr(self,'_noindex_count',0)}</div><div class="lbl">Noindex Pages</div></div>
</div>
<h2>Noindex Issues</h2>
{_noindex_html()}
<h2>Top Errors</h2>
{_rows_html(top_errors)}
<h2>Top Warnings</h2>
{_rows_html(top_warnings)}
<footer>Generated by <strong>Boost It Junior</strong> SEO Audit Tool &nbsp;&middot;&nbsp; {now}</footer>
</body>
</html>\"\"\"

        try:
            fp = filedialog.asksaveasfilename(
                defaultextension=".html",
                filetypes=[("HTML Report", "*.html"), ("All files", "*.*")],
                initialfile=f"SEO_Report_{domain.replace('.', '_')}.html",
                title="Save SEO Audit Report",
            )
            if not fp:
                return
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(html)
            webbrowser.open(f"file:///{fp.replace(chr(92), '/')}")
            self.status_var.set(f"  Report saved: {fp}")
        except Exception as e:
            messagebox.showerror("Report Error", f"Could not save report:\\n{e}")

    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 4: Quick Scan Mode
    # ══════════════════════════════════════════════════════════════════════════

    def _quick_scan(self):
        \"\"\"Pre-set limit=50, depth=2 and launch a fast pre-launch scan.\"\"\"
        self.max_pages_var.set("50")
        self.max_depth_var.set("2")
        self._is_quick_scan = True
        self.prog_label.config(text="Quick Scan Mode — top 50 pages", fg="#F59E0B")
        self._start_crawl()

if __name__ == "__main__":"""
        content = re.sub(r'if __name__ == "__main__":', new_methods, content)
        
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)

apply_patches('boost_it/ui/views/main_window.py')
print('Patched successfully.')
