import re

with open('boost_it/ui/components/settings_dialog.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add a checkbox for JS Rendering
# Let's find where the Save button is created, and insert the checkbox right before it.
old_save = """        # Save Button
        btn_frame = tk.Frame(self, bg=C["bg"])"""

new_save = """        # JS Rendering Checkbox
        self.js_render_var = tk.BooleanVar(value=current_settings.get("js_rendering", False))
        cb_js = ctk.CTkCheckBox(self, text="Enable JS Rendering (Playwright - Slow!)", variable=self.js_render_var,
                                font=("Segoe UI", 12), text_color=C["text"], fg_color=C["brand"], hover_color=C["brand_hover"])
        cb_js.pack(fill="x", padx=20, pady=(15, 0))

        # Save Button
        btn_frame = tk.Frame(self, bg=C["bg"])"""

text = text.replace(old_save, new_save)

# Update _save method
old_save_method = """        new_settings = {
            "concurrency": int(self.conc_slider.get()),
            "delay": float(self.delay_slider.get()),
            "user_agent": self.ua_entry.get().strip(),
            "regex_ignore": self.regex_entry.get().strip()
        }"""
new_save_method = """        new_settings = {
            "concurrency": int(self.conc_slider.get()),
            "delay": float(self.delay_slider.get()),
            "user_agent": self.ua_entry.get().strip(),
            "regex_ignore": self.regex_entry.get().strip(),
            "js_rendering": self.js_render_var.get()
        }"""
text = text.replace(old_save_method, new_save_method)

with open('boost_it/ui/components/settings_dialog.py', 'w', encoding='utf-8') as f:
    f.write(text)
