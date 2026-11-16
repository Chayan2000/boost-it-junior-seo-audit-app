import re
import os

with open(r'boost_it\ui\views\main_window.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Add Share button in UI sidebar
old_report_btn = '''        self._report_btn_sidebar = ctk.CTkButton(
            sidebar_col, text="📊 Generate Report",
            font=("Segoe UI", 9, "bold"),
            fg_color="#1C1C24", text_color="#60A5FA", hover_color="#27272A",
            corner_radius=6, cursor="hand2", command=self._generate_html_report,
            state="disabled"
        )
        self._report_btn_sidebar.pack(fill="x", side="bottom", padx=10, pady=(4, 6))'''

new_report_btn = '''        self._share_btn_sidebar = ctk.CTkButton(
            sidebar_col, text="🎁 Share with Client (Zip)",
            font=("Segoe UI", 9, "bold"),
            fg_color="#4C1D95", text_color="#E9D5FF", hover_color="#5B21B6",
            corner_radius=6, cursor="hand2", command=self._share_with_client,
            state="disabled"
        )
        self._share_btn_sidebar.pack(fill="x", side="bottom", padx=10, pady=(0, 6))

        self._report_btn_sidebar = ctk.CTkButton(
            sidebar_col, text="📊 View HTML Report",
            font=("Segoe UI", 9, "bold"),
            fg_color="#1C1C24", text_color="#60A5FA", hover_color="#27272A",
            corner_radius=6, cursor="hand2", command=self._generate_html_report,
            state="disabled"
        )
        self._report_btn_sidebar.pack(fill="x", side="bottom", padx=10, pady=(4, 6))'''

content = content.replace(old_report_btn, new_report_btn)


# 2. Enable share button on complete
old_enable = '''        self._export_btn_sidebar.configure(state="normal", fg_color=C["card2"], text_color=C["text"])
        self._report_btn_sidebar.configure(state="normal")  # Enable Generate Report
        self.clear_btn.configure(state="normal", fg_color="#27272A", text_color=C["text"], hover_color="#3F3F46")'''

new_enable = '''        self._export_btn_sidebar.configure(state="normal", fg_color=C["card2"], text_color=C["text"])
        self._report_btn_sidebar.configure(state="normal")  # Enable Generate Report
        self._share_btn_sidebar.configure(state="normal")
        self.clear_btn.configure(state="normal", fg_color="#27272A", text_color=C["text"], hover_color="#3F3F46")'''

content = content.replace(old_enable, new_enable)


# 3. Refactor generate_html_report to separate string generation, and make it look premium
old_html_report_start = '''    def _generate_html_report(self):
        """Generate a self-contained HTML audit report and open it in the browser."""
        if not self.db_engine:
            messagebox.showinfo("Report", "No audit data to report. Run a crawl first.")
            return

        from urllib.parse import urlparse'''

old_html_report_end = '''    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 4: Quick Scan Mode'''

import_re = re.search(r'    def _generate_html_report\(self\):.*?    # ══════════════════════════════════════════════════════════════════════════\n    # FEATURE 4:', content, flags=re.DOTALL)
if import_re:
    print("Found HTML report block")

new_html_report = '''    def _get_html_report_string(self):
        if not self.db_engine:
            return None, None
            
        from urllib.parse import urlparse
        import datetime

        url_str = self.url_var.get().strip()
        if not url_str.startswith("http"):
            url_str = "https://" + url_str
        domain = urlparse(url_str).netloc or url_str
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        score, grade, _ = compute_health_score(
            errors=self.stat_errors,
            warnings=self.stat_warnings,
            noindex_count=getattr(self, "_noindex_count", 0),
            no_alt=self.stat_no_alt,
            total_pages=max(self.stat_pages, 1),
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

        tl_bg = "#10B981" if score >= 80 else ("#F59E0B" if score >= 50 else "#EF4444")
        
        from boost_it.utils.settings import load_settings
        settings = load_settings()
        agency_name = settings.get("agency_name", "")
        agency_logo = settings.get("agency_logo", "")

        def _rows_html(rows):
            if not rows:
                return "<div class='empty-state'>\\u2713 No issues found in this category. Great job!</div>"
            out = "<table><thead><tr><th>URL</th><th>Issues Identified</th></tr></thead><tbody>"
            for i, (u, iss) in enumerate(rows):
                iss_clean = (iss or "").replace("<", "&lt;").replace(">", "&gt;")
                iss_bullets = "".join([f"<li>{x.strip()}</li>" for x in iss_clean.split(",") if x.strip()])
                out += f"<tr><td><a href='{u}' target='_blank'>{u}</a></td><td><ul class='issue-list'>{iss_bullets}</ul></td></tr>"
            out += "</tbody></table>"
            return out

        def _noindex_html():
            if not noindex_rows:
                return "<div class='empty-state'>\\u2713 No noindex tags blocking search engines.</div>"
            out = "<div class='alert'><strong>\\U0001f6a8 The following pages are NOT being indexed:</strong><ul>"
            for (u,) in noindex_rows:
                out += f"<li><a href='{u}' target='_blank'>{u}</a></li>"
            out += "</ul></div>"
            return out

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SEO Audit Report \\u2014 {domain}</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root {{ --bg: #f8fafc; --surface: #ffffff; --text: #0f172a; --muted: #64748b; --border: #e2e8f0; --brand: {tl_bg}; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: 'Inter', system-ui, sans-serif; background: var(--bg); color: var(--text); line-height: 1.6; padding: 40px 20px; }}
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
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <div class="header-info">
      <h1>Technical SEO Audit</h1>
      <p>{domain} &bull; {now}</p>
    </div>
    {f"<img src='{agency_logo}' class='agency-logo' alt='Logo'>" if agency_logo else ""}
  </div>
  
  <div class="score-section">
    <div class="score-circle">
      <div class="num">{score}</div>
      <div class="grade">{grade}</div>
    </div>
    <div class="score-text">
      <h2>Overall Site Health</h2>
      <p>This score reflects the ratio of clean pages to pages with technical SEO issues. Focus on fixing Critical Errors first to improve this score.</p>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi"><div class="val">{self.stat_pages}</div><div class="lbl">Pages Crawled</div></div>
    <div class="kpi"><div class="val" style="color:#ef4444">{self.stat_errors}</div><div class="lbl">Errors</div></div>
    <div class="kpi"><div class="val" style="color:#f59e0b">{self.stat_warnings}</div><div class="lbl">Warnings</div></div>
    <div class="kpi"><div class="val">{self.stat_notices}</div><div class="lbl">Notices</div></div>
    <div class="kpi"><div class="val" style="color:#ef4444">{self.stat_broken}</div><div class="lbl">Broken Links</div></div>
    <div class="kpi"><div class="val">{self.stat_no_alt}</div><div class="lbl">Missing Alt Text</div></div>
  </div>

  <div class="content-section">
    <h2>Indexability Blocks</h2>
    {_noindex_html()}

    <h2>Top Critical Errors</h2>
    {_rows_html(top_errors)}

    <h2>Top Warnings</h2>
    {_rows_html(top_warnings)}
  </div>

  <footer>
    This report was generated by <strong>{agency_name or "Boost It Junior"}</strong>. 
    Review the highlighted URLs to improve search engine visibility.
  </footer>
</div>
</body>
</html>"""
        return html, domain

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
                initialfile=f"SEO_Audit_{domain.replace('.', '_')}.zip",
                title="Save Client Delivery ZIP",
            )
            if not fp:
                return
            
            html_filename = f"SEO_Audit_{domain.replace('.', '_')}.html"
            with zipfile.ZipFile(fp, 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(html_filename, html.encode('utf-8'))
                
            self.status_var.set(f"  Client Zip saved: {fp}")
            messagebox.showinfo("Success", f"Client ZIP created successfully!\\n\\nSaved to:\\n{fp}\\n\\nSend this ZIP file to your client.")
        except Exception as e:
            messagebox.showerror("Zip Error", f"Could not create client ZIP:\\n{e}")

    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 4: Quick Scan Mode'''

content = content[:import_re.start()] + new_html_report + content[import_re.end()-73:]

with open(r'boost_it\ui\views\main_window.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Patch applied")
