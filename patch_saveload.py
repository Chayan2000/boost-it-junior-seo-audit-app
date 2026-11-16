import re

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add filedialog import
if "from tkinter import filedialog" not in text:
    text = text.replace("import tkinter as tk", "import tkinter as tk\nfrom tkinter import filedialog")

# Add Save/Load buttons next to Clear
old_clear = """        self.clear_btn = ctk.CTkButton(crawl_inner, text="Clear Audit", font=("Segoe UI", 10),
                                        fg_color=C["card2"], text_color=C["muted"], hover_color="#24242A",
                                        corner_radius=7, width=96, height=36, cursor="hand2",
                                        command=self._clear_audit, state="disabled")
        self.clear_btn.pack(side="left", padx=(8, 0))"""
        
new_clear = """        self.clear_btn = ctk.CTkButton(crawl_inner, text="Clear Audit", font=("Segoe UI", 10),
                                        fg_color=C["card2"], text_color=C["muted"], hover_color="#24242A",
                                        corner_radius=7, width=96, height=36, cursor="hand2",
                                        command=self._clear_audit, state="disabled")
        self.clear_btn.pack(side="left", padx=(8, 0))

        self.save_btn = ctk.CTkButton(crawl_inner, text="Save", font=("Segoe UI", 10),
                                        fg_color=C["card2"], text_color=C["muted"], hover_color="#24242A",
                                        corner_radius=7, width=60, height=36, cursor="hand2",
                                        command=self._save_audit, state="disabled")
        self.save_btn.pack(side="left", padx=(8, 0))

        self.load_btn = ctk.CTkButton(crawl_inner, text="Load", font=("Segoe UI", 10),
                                        fg_color=C["card2"], text_color=C["text"], hover_color="#24242A",
                                        corner_radius=7, width=60, height=36, cursor="hand2",
                                        command=self._load_audit, state="normal")
        self.load_btn.pack(side="left", padx=(8, 0))"""

text = text.replace(old_clear, new_clear)

# Make sure state changes properly in _finish
old_finish = """        self.clear_btn.configure(state="normal", fg_color="#27272A", text_color=C["text"], hover_color="#3F3F46")"""
new_finish = """        self.clear_btn.configure(state="normal", fg_color="#27272A", text_color=C["text"], hover_color="#3F3F46")
        self.save_btn.configure(state="normal", fg_color="#27272A", text_color=C["text"], hover_color="#3F3F46")"""
text = text.replace(old_finish, new_finish)

# Add _save_audit and _load_audit methods
# Let's insert them after _clear_audit
old_clear_audit_end = """        while not self.ui_queue.empty():
            try:
                self.ui_queue.get_nowait()
            except queue.Empty:
                break"""

# We'll need shutil
if "import shutil" not in text:
    text = text.replace("import os", "import os\nimport shutil")

new_methods = """
    def _save_audit(self):
        if not self.db_engine:
            return
        # Ensure latest data is flushed
        self.db_engine.stop_and_flush()
        
        filepath = filedialog.asksaveasfilename(
            defaultextension=".seospider",
            filetypes=[("Boost It Audit Files", "*.seospider"), ("All Files", "*.*")],
            title="Save Audit"
        )
        if not filepath:
            return
        
        try:
            db_path = self.db_engine.db_path
            shutil.copy2(db_path, filepath)
            self.status_var.set(f"  Audit saved to {os.path.basename(filepath)}")
        except Exception as e:
            self.status_var.set(f"  Error saving audit: {e}")

    def _load_audit(self):
        filepath = filedialog.askopenfilename(
            filetypes=[("Boost It Audit Files", "*.seospider"), ("All Files", "*.*")],
            title="Load Audit"
        )
        if not filepath:
            return
        
        # Stop current
        self._stop_crawl()
        self._clear_audit()
        
        try:
            target_path = self.db_engine.db_path
            if self.db_engine:
                self.db_engine.close()
                self.db_engine = None
                
            shutil.copy2(filepath, target_path)
            
            # Reinit engine
            from boost_it.repositories.database import DuckDBStorageEngine
            self.db_engine = DuckDBStorageEngine(target_path, reset=False)
            
            # Fetch total count to pass to _on_done
            with self.db_engine.get_connection() as conn:
                try:
                    count = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
                except:
                    count = 0
            
            self._empty_frame.place_forget()
            
            # Hide load/clear overlay in topbar
            self._topbar_domain_btn.configure(text=f"Loaded: {os.path.basename(filepath)}", state="normal")
            self._topbar_domain_btn.pack(side="left")
            
            self._on_done(count, stopped=True)
            self.status_var.set(f"  Audit loaded successfully.")
            
        except Exception as e:
            self.status_var.set(f"  Error loading audit: {e}")
            print(f"Error loading: {e}")
"""

text = text.replace(old_clear_audit_end, old_clear_audit_end + new_methods)

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
