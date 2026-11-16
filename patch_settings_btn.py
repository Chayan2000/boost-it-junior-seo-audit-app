import re

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add import
import_statement = "from boost_it.ui.components.settings_dialog import SettingsDialog, load_settings\n"
text = text.replace('from boost_it.controllers.dashboard_controller import DashboardController', import_statement + 'from boost_it.controllers.dashboard_controller import DashboardController')

# Add button
button_code = """self._topbar_domain_btn.pack(side="left")

        # Settings button
        self._settings_btn = ctk.CTkButton(topbar, text="⚙ Settings", font=("Segoe UI", 9, "bold"),
                                           fg_color=C["card2"], hover_color="#24242A", text_color=C["muted"],
                                           height=28, width=80, corner_radius=7, command=self._open_settings)
        self._settings_btn.pack(side="left", padx=(10, 0))
"""
text = text.replace('self._topbar_domain_btn.pack(side="left")', button_code)

# Add _open_settings method and settings loading
methods = """
    def _open_settings(self):
        SettingsDialog(self)

    def _start_crawl(self):
"""
text = text.replace('    def _start_crawl(self):', methods)

# Pass settings to crawl
crawl_call = """
        settings = load_settings()
        self._crawl_thread = threading.Thread(
            target=crawl,
            args=(url, mp, md, self.robots_var.get(), settings["concurrency"], self.db_engine, self.ui_queue, self._on_done, settings),
            daemon=True
        )
"""

old_crawl_call = """
        self._crawl_thread = threading.Thread(
            target=crawl,
            args=(url, mp, md, self.robots_var.get(), 5, self.db_engine, self.ui_queue, self._on_done),
            daemon=True
        )
"""
text = text.replace(old_crawl_call.strip(), crawl_call.strip())

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
