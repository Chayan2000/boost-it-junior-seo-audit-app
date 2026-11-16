import re
import os

with open(r'boost_it\ui\views\main_window.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Add "Compare Environments" to SIDEBAR_SECTIONS
old_sections = '''        SIDEBAR_SECTIONS = [
            ("Overview", [("\\uE9D9", "Issues Dashboard"), ("\\uE7C3", "All Pages"), ("\\uE71C", "Issues Only"), ("\\uE711", "Errors"), ("\\uE7BA", "Warnings"), ("\\uE946", "Notices")]),
            ("Content Audit",  [("\\uE8D2", "Meta"), ("\\uE7B3", "Headings"), ("\\uEB9F", "Images"), ("\\uE71B", "Links"), ("\\uE8AB", "Internal Links")]),
            ("Technical SEO", [("\\uE713", "Technical"), ("\\uE8C8", "Duplicates"), ("\\uE81C", "Server Logs")]),
            ("Agency Tools", [("\\uE930", "Pre-Launch Checklist")]),
        ]'''

new_sections = '''        SIDEBAR_SECTIONS = [
            ("Overview", [("\\uE9D9", "Issues Dashboard"), ("\\uE7C3", "All Pages"), ("\\uE71C", "Issues Only"), ("\\uE711", "Errors"), ("\\uE7BA", "Warnings"), ("\\uE946", "Notices")]),
            ("Content Audit",  [("\\uE8D2", "Meta"), ("\\uE7B3", "Headings"), ("\\uEB9F", "Images"), ("\\uE71B", "Links"), ("\\uE8AB", "Internal Links")]),
            ("Technical SEO", [("\\uE713", "Technical"), ("\\uE8C8", "Duplicates"), ("\\uE81C", "Server Logs")]),
            ("Agency Tools", [("\\uE930", "Pre-Launch Checklist"), ("\\uE81E", "Compare Environments")]),
        ]'''

content = content.replace(old_sections, new_sections)

# 2. Wire up the frame builder
old_frame_builder = '''            elif label == "Pre-Launch Checklist":
                self._build_prelaunch_frame(f)
            else:
                self._trees[label] = self._build_tree_frame(f, TAB_COLUMNS.get(label, []))'''

new_frame_builder = '''            elif label == "Pre-Launch Checklist":
                self._build_prelaunch_frame(f)
            elif label == "Compare Environments":
                self._build_compare_frame(f)
            else:
                self._trees[label] = self._build_tree_frame(f, TAB_COLUMNS.get(label, []))'''

content = content.replace(old_frame_builder, new_frame_builder)

# 3. Wire up _select_tab to hide header
old_hide_header = '''            if label in ("Issues Dashboard", "Pre-Launch Checklist"):
                if self._tabs_header.winfo_manager():
                    self._tabs_header.pack_forget()'''

new_hide_header = '''            if label in ("Issues Dashboard", "Pre-Launch Checklist", "Compare Environments"):
                if self._tabs_header.winfo_manager():
                    self._tabs_header.pack_forget()'''

content = content.replace(old_hide_header, new_hide_header)

# 4. Inject the Compare method at the end
COMPARE_CODE = '''
    # ══════════════════════════════════════════════════════════════════════════
    # FEATURE 6: Compare Environments
    # ══════════════════════════════════════════════════════════════════════════

    def _build_compare_frame(self, parent):
        """Build the Staging vs Live comparison view."""
        header = tk.Frame(parent, bg=C["card"], pady=0)
        header.pack(fill="x", padx=24, pady=(20, 0))
        tk.Label(header, text="\\U0001f504  Compare Environments (Staging vs Live)",
                 font=("Segoe UI", 15, "bold"), bg=C["card"], fg=C["text"]).pack(side="left")

        tk.Label(parent,
                 text="Crawl your Staging site first. Then, load a saved crawl (.seospider) of your Live site to see what changed.",
                 font=("Segoe UI", 9), bg=C["card"], fg=C["muted"]).pack(anchor="w", padx=24, pady=(4, 12))

        controls = tk.Frame(parent, bg=C["card"])
        controls.pack(fill="x", padx=24, pady=(0, 12))
        
        self._compare_btn = ctk.CTkButton(
            controls, text="\\U0001f4c2 Load Saved Live Scan", font=("Segoe UI", 10, "bold"),
            fg_color=C["brand"], text_color="#111114", hover_color=C["brand2"],
            corner_radius=6, command=self._run_comparison
        )
        self._compare_btn.pack(side="left")
        
        self._compare_status_var = tk.StringVar(value="")
        tk.Label(controls, textvariable=self._compare_status_var, font=("Segoe UI", 9), bg=C["card"], fg=C["text"]).pack(side="left", padx=12)

        tk.Frame(parent, bg=C["border"], height=1).pack(fill="x", padx=24)

        # Container for the results tree
        self._compare_results_frame = tk.Frame(parent, bg=C["card"])
        self._compare_results_frame.pack(fill="both", expand=True, padx=24, pady=16)
        
        # Build Treeview for Diff
        from tkinter import ttk
        columns = ("path", "change_type", "live_val", "staging_val")
        self._compare_tree = ttk.Treeview(self._compare_results_frame, columns=columns, show="headings", selectmode="browse")
        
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
            
        self._compare_status_var.set(f"Comparing against: {os.path.basename(fp)}")
        
        for item in self._compare_tree.get_children():
            self._compare_tree.delete(item)
            
        try:
            with self.db_engine.get_connection() as conn:
                # Attach the live db
                conn.execute(f"ATTACH '{fp}' AS live (READ_ONLY)")
                
                query = """
                WITH s AS (
                    SELECT 
                        url,
                        regexp_replace(regexp_replace(url, '^https?://', ''), '^[^/]+', '') as path,
                        status_code, title, meta_description, is_indexable
                    FROM pages
                ),
                l AS (
                    SELECT 
                        url,
                        regexp_replace(regexp_replace(url, '^https?://', ''), '^[^/]+', '') as path,
                        status_code, title, meta_description, is_indexable
                    FROM live.pages
                )
                SELECT 
                    s.path,
                    l.status_code as live_status, s.status_code as staging_status,
                    l.title as live_title, s.title as staging_title,
                    l.meta_description as live_desc, s.meta_description as staging_desc,
                    l.is_indexable as live_idx, s.is_indexable as staging_idx
                FROM s
                JOIN l ON s.path = l.path
                WHERE s.status_code != l.status_code 
                   OR COALESCE(s.title,'') != COALESCE(l.title,'')
                   OR COALESCE(s.meta_description,'') != COALESCE(l.meta_description,'')
                   OR COALESCE(s.is_indexable,TRUE) != COALESCE(l.is_indexable,TRUE)
                """
                diffs = conn.execute(query).fetchall()
                
                conn.execute("DETACH live")
                
                if not diffs:
                    self._compare_tree.insert("", "end", values=("No differences found!", "", "", ""), tags=("notice",))
                    return
                    
                for row in diffs:
                    path = row[0] or "/"
                    l_stat, s_stat = row[1], row[2]
                    l_tit, s_tit = row[3] or "", row[4] or ""
                    l_desc, s_desc = row[5] or "", row[6] or ""
                    l_idx, s_idx = row[7], row[8]
                    
                    if l_stat != s_stat:
                        tag = "error" if str(s_stat).startswith('4') or str(s_stat).startswith('5') else "warning"
                        self._compare_tree.insert("", "end", values=(path, "Status Code", l_stat, s_stat), tags=(tag,))
                    if l_idx != s_idx:
                        tag = "error" if not s_idx else "notice"
                        self._compare_tree.insert("", "end", values=(path, "Indexability", "Indexable" if l_idx else "Noindex", "Indexable" if s_idx else "Noindex"), tags=(tag,))
                    if l_tit != s_tit:
                        tag = "warning" if not s_tit else "notice"
                        self._compare_tree.insert("", "end", values=(path, "Title", l_tit[:50], s_tit[:50]), tags=(tag,))
                    if l_desc != s_desc:
                        tag = "warning" if not s_desc else "notice"
                        self._compare_tree.insert("", "end", values=(path, "Meta Desc", l_desc[:50], s_desc[:50]), tags=(tag,))
                        
        except Exception as e:
            messagebox.showerror("Compare Error", f"Failed to compare environments:\\n{e}")
'''

old_main = '''if __name__ == "__main__":
    app = App()
    app.mainloop()'''

new_main = COMPARE_CODE + '\n\nif __name__ == "__main__":\n    app = App()\n    app.mainloop()\n'

content = content.replace(old_main, new_main)

with open(r'boost_it\ui\views\main_window.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Patch 3 applied")
