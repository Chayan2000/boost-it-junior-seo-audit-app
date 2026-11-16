import re

with open('boost_it/ui/components/settings_dialog.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Update default settings
content = re.sub(
    r'("js_rendering": False)',
    r'\1,\n        "agency_name": "",\n        "agency_logo": ""',
    content
)

# Update geometry
content = content.replace('"480x460"', '"480x640"')

# Add White Label UI
wl_ui = """
        # ── White-Label Reporting ──
        wl_lbl = tk.Label(main_frame, text="White-Label Reporting", font=("Segoe UI", 11, "bold"), bg=C["bg"], fg=C["text"])
        wl_lbl.pack(anchor="w", pady=(20, 5))
        
        row5 = tk.Frame(main_frame, bg=C["bg"])
        row5.pack(fill="x", pady=2)
        tk.Label(row5, text="Agency Name:", font=("Segoe UI", 10), bg=C["bg"], fg=C["text"]).pack(side="left")
        self.agency_name_var = tk.StringVar(value=self.current_settings.get("agency_name", ""))
        ctk.CTkEntry(row5, textvariable=self.agency_name_var, font=("Segoe UI", 9), fg_color=C["input"], text_color=C["text"], border_color=C["border"], width=200).pack(side="right", padx=(10, 0))

        row6 = tk.Frame(main_frame, bg=C["bg"])
        row6.pack(fill="x", pady=(8, 0))
        tk.Label(row6, text="Agency Logo URL:", font=("Segoe UI", 10), bg=C["bg"], fg=C["text"]).pack(side="left")
        self.agency_logo_var = tk.StringVar(value=self.current_settings.get("agency_logo", ""))
        ctk.CTkEntry(row6, textvariable=self.agency_logo_var, font=("Segoe UI", 9), fg_color=C["input"], text_color=C["text"], border_color=C["border"], width=200).pack(side="right", padx=(10, 0))

        # Buttons"""
content = content.replace('        # Buttons', wl_ui)

# Update _save_and_close
save_patch = """            "js_rendering": self.js_render_var.get(),
            "agency_name": self.agency_name_var.get().strip(),
            "agency_logo": self.agency_logo_var.get().strip()"""
content = content.replace('            "js_rendering": self.js_render_var.get()', save_patch)

with open('boost_it/ui/components/settings_dialog.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('settings_dialog patched')
