with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

import_stmt = 'from boost_it.ui.components.settings_dialog import SettingsDialog, load_settings\n'
text = text.replace(import_stmt, '', 1) # replace one instance of import

btn_block = """        # Settings button
        self._settings_btn = ctk.CTkButton(topbar, text="⚙ Settings", font=("Segoe UI", 9, "bold"),
                                           fg_color=C["card2"], hover_color="#24242A", text_color=C["muted"],
                                           height=28, width=80, corner_radius=7, command=self._open_settings)
        self._settings_btn.pack(side="left", padx=(10, 0))
"""
text = text.replace(btn_block, '', 1) # replace one instance of button

open_settings_block = """    def _open_settings(self):
        SettingsDialog(self)

"""
text = text.replace(open_settings_block, '', 1)

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
