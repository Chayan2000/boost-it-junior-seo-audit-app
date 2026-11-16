import os
import json

SETTINGS_FILE = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'settings.json')

with open('boost_it/ui/components/settings_dialog.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Replace the Custom User-Agent block
old_ua_block = """        # User Agent
        row3 = tk.Frame(main_frame, bg=C["bg"])
        row3.pack(fill="x", pady=(15, 5))
        tk.Label(row3, text="Custom User-Agent:", font=("Segoe UI", 10), bg=C["bg"], fg=C["text"]).pack(anchor="w")
        self.ua_var = tk.StringVar(value=self.current_settings["user_agent"])
        ctk.CTkEntry(main_frame, textvariable=self.ua_var, font=("Cascadia Mono", 9), 
                     fg_color=C["input"], text_color=C["text"], border_color=C["border"]).pack(fill="x")"""

new_ua_block = """        # User Agent
        row3 = tk.Frame(main_frame, bg=C["bg"])
        row3.pack(fill="x", pady=(15, 5))
        tk.Label(row3, text="Custom User-Agent:", font=("Segoe UI", 10), bg=C["bg"], fg=C["text"]).pack(anchor="w")
        self.ua_var = tk.StringVar(value=self.current_settings.get("user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 BoostItJunior/2.0"))
        ua_options = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 BoostItJunior/2.0",
            "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
            "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
        ]
        ctk.CTkComboBox(main_frame, variable=self.ua_var, values=ua_options, font=("Cascadia Mono", 9),
                        dropdown_font=("Cascadia Mono", 9), fg_color=C["input"], text_color=C["text"], 
                        border_color=C["border"], button_color=C["card2"]).pack(fill="x")"""

text = text.replace(old_ua_block, new_ua_block)

# Add JS Rendering checkbox
old_regex_block = """        # Regex Ignore
        row4 = tk.Frame(main_frame, bg=C["bg"])
        row4.pack(fill="x", pady=(15, 5))
        tk.Label(row4, text="Regex Ignore Patterns (e.g. /wp-admin/):", font=("Segoe UI", 10), bg=C["bg"], fg=C["text"]).pack(anchor="w")
        self.regex_var = tk.StringVar(value=self.current_settings["regex_ignore"])
        ctk.CTkEntry(main_frame, textvariable=self.regex_var, font=("Cascadia Mono", 9), 
                     fg_color=C["input"], text_color=C["text"], border_color=C["border"]).pack(fill="x")"""

new_regex_block = old_regex_block + """
        
        # JS Rendering
        self.js_render_var = tk.BooleanVar(value=self.current_settings.get("js_rendering", False))
        cb_js = ctk.CTkCheckBox(main_frame, text="Enable JS Rendering (Playwright - Slow!)", variable=self.js_render_var,
                                font=("Segoe UI", 11), text_color=C["text"], fg_color=C["brand"], hover_color=C["brand2"])
        cb_js.pack(fill="x", pady=(20, 0))"""

text = text.replace(old_regex_block, new_regex_block)

# Adjust height
text = text.replace('self.geometry("480x420")', 'self.geometry("480x460")')

# Update save and close
old_save_close = """    def _save_and_close(self):
        new_settings = {
            "concurrency": int(float(self.concurrency_var.get())),
            "crawl_delay": float(self.delay_var.get()),
            "user_agent": self.ua_var.get().strip(),
            "regex_ignore": self.regex_var.get().strip()
        }"""
new_save_close = """    def _save_and_close(self):
        new_settings = {
            "concurrency": int(float(self.concurrency_var.get())),
            "crawl_delay": float(self.delay_var.get()),
            "user_agent": self.ua_var.get().strip(),
            "regex_ignore": self.regex_var.get().strip(),
            "js_rendering": self.js_render_var.get()
        }"""
text = text.replace(old_save_close, new_save_close)

# update default settings in load_settings
old_default = """        "crawl_delay": 0.0,
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 BoostItJunior/2.0",
        "regex_ignore": ""
    }"""
new_default = """        "crawl_delay": 0.0,
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 BoostItJunior/2.0",
        "regex_ignore": "",
        "js_rendering": False
    }"""
text = text.replace(old_default, new_default)

with open('boost_it/ui/components/settings_dialog.py', 'w', encoding='utf-8') as f:
    f.write(text)
