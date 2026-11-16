import re

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

new_init = """        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._bind_shortcuts()"""
text = text.replace('        self.protocol("WM_DELETE_WINDOW", self._on_close)', new_init)

methods = """
    def _bind_shortcuts(self):
        self.bind("<Escape>", lambda e: self.focus_set())
        self.bind("<Control-f>", self._focus_search)
        self.bind("<Control-Return>", lambda e: self._start_crawl())

    def _focus_search(self, event=None):
        # Depending on the active tab, focus the right search entry
        if self._active == "Server Logs":
            # wait, log search entry is not saved as instance var, let's just focus normal search
            pass
        if hasattr(self, "_search_entry"):
            self._search_entry.focus()
            self._search_entry.select_range(0, "end")

"""
text = text.replace('    def _on_close(self):', methods + '    def _on_close(self):')

text = text.replace('search_entry = ctk.CTkEntry(', 'self._search_entry = ctk.CTkEntry(')
text = text.replace('search_entry.pack', 'self._search_entry.pack')
text = text.replace('search_entry.bind', 'self._search_entry.bind')
text = text.replace('search_entry.get', 'self._search_entry.get')

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
