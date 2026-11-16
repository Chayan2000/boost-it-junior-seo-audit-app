import re

with open('main.py', 'r', encoding='utf-8') as f:
    code = f.read()

# 1. Replace URL Entry
code = code.replace(
'''url_e = tk.Entry(tb, textvariable=self.url_var,
                         font=("Segoe UI", 11), relief="flat",
                         bg="#F8FAFC", fg=C["text"],
                         insertbackground=C["brand"],
                         highlightthickness=1,
                         highlightbackground=C["border"],
                         highlightcolor=C["brand"], width=42)
        url_e.pack(side="left", padx=(6, 14), ipady=5)''',
'''url_e = ctk.CTkEntry(tb, textvariable=self.url_var,
                         font=("Segoe UI", 13),
                         fg_color="#F8FAFC", text_color=C["text"],
                         border_color=C["border"], border_width=1,
                         width=350, height=34)
        url_e.pack(side="left", padx=(6, 14))'''
)

# 2. Replace Max Pages Entry
code = code.replace(
'''tk.Entry(tb, textvariable=self.max_pages_var, width=6,
                 font=("Segoe UI", 11), relief="flat", bg="#F8FAFC", fg=C["text"],
                 highlightthickness=1, highlightbackground=C["border"],
                 highlightcolor=C["brand"]).pack(side="left", padx=(6, 14), ipady=5)''',
'''ctk.CTkEntry(tb, textvariable=self.max_pages_var, width=80, height=34,
                 font=("Segoe UI", 13), fg_color="#F8FAFC", text_color=C["text"],
                 border_color=C["border"], border_width=1).pack(side="left", padx=(6, 14))'''
)

# 3. Replace Depth Entry
code = code.replace(
'''tk.Entry(tb, textvariable=self.max_depth_var, width=4,
                 font=("Segoe UI", 11), relief="flat", bg="#F8FAFC", fg=C["text"],
                 highlightthickness=1, highlightbackground=C["border"],
                 highlightcolor=C["brand"]).pack(side="left", padx=(6, 14), ipady=5)''',
'''ctk.CTkEntry(tb, textvariable=self.max_depth_var, width=60, height=34,
                 font=("Segoe UI", 13), fg_color="#F8FAFC", text_color=C["text"],
                 border_color=C["border"], border_width=1).pack(side="left", padx=(6, 14))'''
)

# 4. Replace Checkbutton
code = code.replace(
'''tk.Checkbutton(tb, text="Respect robots.txt",
                       variable=self.robots_var,
                       font=("Segoe UI", 9), bg=C["card"], fg=C["muted"],
                       activebackground=C["card"], selectcolor=C["card"],
                       relief="flat", cursor="hand2").pack(side="left", padx=(0, 16))''',
'''ctk.CTkCheckBox(tb, text="Respect robots.txt", variable=self.robots_var,
                        font=("Segoe UI", 12), text_color=C["muted"],
                        checkbox_width=20, checkbox_height=20,
                        border_width=1, corner_radius=4,
                        fg_color=C["brand"], cursor="hand2").pack(side="left", padx=(0, 16))'''
)

# 5. Replace Start/Stop Buttons to use CTkButton
# The _pill_btn function is defined as:
old_pill_btn = '''    def _pill_btn(self, parent, text, bg, fg, abg, cmd):
        b = tk.Button(parent, text=text, font=("Segoe UI", 9, "bold"),
                      bg=bg, fg=fg, activebackground=abg, activeforeground="#FFFFFF",
                      relief="flat", bd=0, padx=14, pady=5, cursor="hand2", command=cmd)
        b.bind("<Enter>", lambda e: b.config(bg=abg))
        b.bind("<Leave>", lambda e: b.config(bg=bg) if b["state"]=="normal" else None)
        return b'''

new_pill_btn = '''    def _pill_btn(self, parent, text, bg, fg, abg, cmd):
        b = ctk.CTkButton(parent, text=text, font=("Segoe UI", 13, "bold"),
                          fg_color=bg, text_color=fg, hover_color=abg,
                          corner_radius=18, width=110, height=34, cursor="hand2", command=cmd)
        return b'''

code = code.replace(old_pill_btn, new_pill_btn)

# Stop button configuration uses tk.Button specific kwargs, we need to fix that
code = code.replace('''self.stop_btn.config(state="disabled", bg="#E5E7EB",
                             fg="#9CA3AF", activebackground="#E5E7EB")''',
'''self.stop_btn.configure(state="disabled", fg_color="#E5E7EB", text_color="#9CA3AF")''')

# In _start_crawl, we need to update how we disable/enable buttons
code = code.replace('''self.start_btn.config(state="disabled", bg="#E5E7EB", fg="#9CA3AF")
        self.stop_btn.config(state="normal", bg=C["danger"], fg="#FFFFFF")''',
'''self.start_btn.configure(state="disabled", fg_color="#E5E7EB", text_color="#9CA3AF")
        self.stop_btn.configure(state="normal", fg_color=C["danger"], text_color="#FFFFFF")''')

# In _finish, restore button states
code = code.replace('''self.start_btn.config(state="normal", bg=C["brand"], fg="#FFFFFF")
        self.stop_btn.config(state="disabled", bg="#E5E7EB", fg="#9CA3AF")''',
'''self.start_btn.configure(state="normal", fg_color=C["brand"], text_color="#FFFFFF")
        self.stop_btn.configure(state="disabled", fg_color="#E5E7EB", text_color="#9CA3AF")''')

# Fix progress bar
code = code.replace('''self.progress_bar = ttk.Progressbar(
            prog_row, variable=self.progress_var, maximum=100,
            style="TProgressbar", length=100)''',
'''self.progress_bar = ctk.CTkProgressBar(prog_row, variable=self.progress_var,
                                               width=100, height=8, corner_radius=4,
                                               progress_color=C["brand"], fg_color="#E2E8F0")
        self.progress_bar.set(0)''')

code = code.replace('''self.progress_var.set(pct)''', '''self.progress_bar.set(pct / 100.0)''')

# Enhance stat cards: Change tk.Frame to ctk.CTkFrame for rounded corners
old_stat_card = '''            card = tk.Frame(cf, bg=C["card"], highlightthickness=1,
                            highlightbackground=C["border"])'''
new_stat_card = '''            card = ctk.CTkFrame(cf, fg_color=C["card"], border_width=1,
                                border_color=C["border"], corner_radius=8)'''
code = code.replace(old_stat_card, new_stat_card)

# Change export btn in sidebar
old_export_btn = '''        self._export_btn_sidebar = tk.Button(
            sidebar, text="⬇  Export CSV",
            font=("Segoe UI", 10, "bold"),
            bg="#312E81", fg="#A5B4FC",
            activebackground="#4338CA", activeforeground="#FFFFFF",
            relief="flat", bd=0, padx=14, pady=9, cursor="hand2",
            command=self._export_csv)'''
new_export_btn = '''        self._export_btn_sidebar = ctk.CTkButton(
            sidebar, text="⬇  Export CSV",
            font=("Segoe UI", 13, "bold"),
            fg_color="#312E81", text_color="#A5B4FC", hover_color="#4338CA",
            corner_radius=6, cursor="hand2", command=self._export_csv)'''
code = code.replace(old_export_btn, new_export_btn)


with open('main.py', 'w', encoding='utf-8') as f:
    f.write(code)
print("Applied UX improvements to main.py")
