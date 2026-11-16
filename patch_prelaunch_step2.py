PRELAUNCH_CODE = '''
    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 5: Pre-Launch Checklist
    # ══════════════════════════════════════════════════════════════════════════

    def _build_prelaunch_frame(self, parent):
        """Build the Pre-Launch Checklist view (static scaffold, populated by _refresh_prelaunch_checklist)."""
        self._prelaunch_parent = parent

        # Header
        header = tk.Frame(parent, bg=C["card"], pady=0)
        header.pack(fill="x", padx=24, pady=(20, 0))
        tk.Label(header, text="\\U0001f680  Pre-Launch SEO Checklist",
                 font=("Segoe UI", 15, "bold"), bg=C["card"], fg=C["text"]).pack(side="left")
        self._prelaunch_verdict_var = tk.StringVar(value="")
        self._prelaunch_verdict_lbl = tk.Label(
            header, textvariable=self._prelaunch_verdict_var,
            font=("Segoe UI", 11, "bold"), bg=C["card"], fg="#22C55E",
            padx=12, pady=4
        )
        self._prelaunch_verdict_lbl.pack(side="right")

        tk.Label(parent,
                 text="Run a scan first. This checklist grades your site against the most critical pre-launch SEO requirements.",
                 font=("Segoe UI", 9), bg=C["card"], fg=C["muted"]).pack(anchor="w", padx=24, pady=(4, 12))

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
            scroll_frame, text="No audit data yet.\\nRun a Full Scan or Quick Scan first, then come back here.",
            font=("Segoe UI", 12), bg=C["card"], fg=C["muted"], justify="center"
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
                             text="No audit data yet.\\nRun a Full Scan or Quick Scan first, then come back here.",
                             font=("Segoe UI", 12), bg=C["card"], fg=C["muted"], justify="center").pack(pady=60)
                    self._prelaunch_verdict_var.set("")
                    return

                errors_count     = conn.execute("SELECT COUNT(*) FROM pages WHERE issue_count > 0 AND issues LIKE \'%[Error]%\'").fetchone()[0] or 0
                missing_title    = conn.execute("SELECT COUNT(*) FROM pages WHERE (title IS NULL OR title = \\'\\') AND status_code = 200").fetchone()[0] or 0
                dup_title_q      = conn.execute("SELECT COUNT(*) FROM (SELECT title FROM pages WHERE title IS NOT NULL AND title != \\'\\' GROUP BY LOWER(title) HAVING COUNT(*) > 1)").fetchone()[0] or 0
                missing_desc     = conn.execute("SELECT COUNT(*) FROM pages WHERE (meta_description IS NULL OR meta_description = \\'\\') AND status_code = 200").fetchone()[0] or 0
                noindex_count    = conn.execute("SELECT COUNT(*) FROM pages WHERE is_indexable = FALSE AND status_code = 200").fetchone()[0] or 0
                broken_links     = conn.execute("SELECT COUNT(*) FROM pages WHERE status_code >= 400").fetchone()[0] or 0
                missing_h1       = conn.execute("SELECT COUNT(*) FROM pages WHERE h1_count = 0 AND status_code = 200").fetchone()[0] or 0
                missing_alt      = conn.execute("SELECT COUNT(*) FROM pages WHERE images_without_alt > 0 AND status_code = 200").fetchone()[0] or 0
                missing_canon    = conn.execute("SELECT COUNT(*) FROM pages WHERE (canonical IS NULL OR canonical = \\'\\') AND status_code = 200").fetchone()[0] or 0
                redirect_chains  = conn.execute("SELECT COUNT(*) FROM pages WHERE issues LIKE \'%Redirect chain%\'").fetchone()[0] or 0
                hreflang_errors  = conn.execute("SELECT COUNT(*) FROM pages WHERE issues LIKE \'%hreflang%Error%\'").fetchone()[0] or 0
        except Exception as e:
            tk.Label(self._prelaunch_scroll, text=f"Error reading data:\\n{e}",
                     font=("Segoe UI", 10), bg=C["card"], fg=C["danger"]).pack(pady=30)
            return

        # Define checklist items: (category, label, detail, is_pass)
        checks = [
            ("Critical",   "No Broken Links (4xx/5xx)",         f"{broken_links} broken page(s) found",      broken_links == 0),
            ("Critical",   "No Noindex on Public Pages",         f"{noindex_count} page(s) blocked from index", noindex_count == 0),
            ("Critical",   "All Pages Have a Title Tag",         f"{missing_title} page(s) missing title",    missing_title == 0),
            ("Critical",   "No Duplicate Title Tags",            f"{dup_title_q} duplicate title(s)",         dup_title_q == 0),
            ("Important",  "All Pages Have Meta Description",    f"{missing_desc} page(s) missing description", missing_desc == 0),
            ("Important",  "All Pages Have an H1 Tag",           f"{missing_h1} page(s) missing H1",          missing_h1 == 0),
            ("Important",  "All Images Have Alt Text",           f"{missing_alt} page(s) have images missing alt text", missing_alt == 0),
            ("Important",  "No Redirect Chains",                 f"{redirect_chains} redirect chain(s) detected", redirect_chains == 0),
            ("Advisory",   "All Pages Have Canonical Tags",      f"{missing_canon} page(s) missing canonical", missing_canon == 0),
            ("Advisory",   "No Hreflang Errors",                 f"{hreflang_errors} hreflang error(s) found", hreflang_errors == 0),
        ]

        passes = sum(1 for _, _, _, ok in checks if ok)
        total_checks = len(checks)
        pct = int(passes / total_checks * 100)

        # Verdict banner
        if pct == 100:
            verdict = "\\u2705  READY TO LAUNCH"
            verdict_color = "#22C55E"
        elif pct >= 70:
            verdict = f"\\u26a0\\ufe0f  ALMOST READY \\u2014 {total_checks - passes} issue(s) to fix"
            verdict_color = "#F59E0B"
        else:
            verdict = f"\\U0001f6ab  NOT READY \\u2014 {total_checks - passes} critical issue(s)"
            verdict_color = C["danger"]

        self._prelaunch_verdict_var.set(verdict)
        self._prelaunch_verdict_lbl.configure(fg=verdict_color)

        # Score row
        prog_frame = tk.Frame(self._prelaunch_scroll, bg=C["card"])
        prog_frame.pack(fill="x", padx=24, pady=(16, 4))
        tk.Label(prog_frame, text=f"Score: {pct}% ({passes}/{total_checks} checks passed)",
                 font=("Segoe UI", 10, "bold"), bg=C["card"], fg=C["text"]).pack(anchor="w")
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
                         font=("Segoe UI", 8, "bold"), bg=C["card"],
                         fg=cat_colors.get(cat, C["muted"])).pack(anchor="w", padx=24, pady=(14, 2))

            border_color = "#22C55E" if is_pass else cat_colors.get(cat, C["border"])
            card = tk.Frame(self._prelaunch_scroll, bg=C["card2"],
                            highlightthickness=1, highlightbackground=border_color)
            card.pack(fill="x", padx=24, pady=3)

            status_icon = "\\u2705" if is_pass else "\\u274c"
            status_color = "#22C55E" if is_pass else cat_colors.get(cat, C["muted"])

            tk.Label(card, text=status_icon, font=("Segoe UI", 14),
                     bg=C["card2"], fg=status_color, padx=10, pady=10).pack(side="left")
            text_col = tk.Frame(card, bg=C["card2"])
            text_col.pack(side="left", fill="x", expand=True, pady=8)
            tk.Label(text_col, text=label, font=("Segoe UI", 10, "bold"),
                     bg=C["card2"], fg=C["text"], anchor="w").pack(anchor="w")
            if not is_pass:
                tk.Label(text_col, text=detail, font=("Segoe UI", 9),
                         bg=C["card2"], fg=status_color, anchor="w").pack(anchor="w")

        tk.Frame(self._prelaunch_scroll, bg=C["card"], height=20).pack()
'''

with open(r'boost_it\ui\views\main_window.py', 'r', encoding='utf-8') as f:
    content = f.read()

old_main = '''if __name__ == "__main__":
    app = App()
    app.mainloop()'''

new_main = PRELAUNCH_CODE + '\n\nif __name__ == "__main__":\n    app = App()\n    app.mainloop()\n'

content = content.replace(old_main, new_main)

with open(r'boost_it\ui\views\main_window.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Step 2: Pre-launch methods injected")
