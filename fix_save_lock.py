import os

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

old_func = """    def _save_audit(self):
        if not self.db_engine:
            return
        # Ensure latest data is flushed
        self.db_engine.stop_and_flush()

        saved_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'SavedAudits')
        os.makedirs(saved_dir, exist_ok=True)
        
        from urllib.parse import urlparse
        import datetime
        url = self.url_var.get().strip()
        if not url.startswith("http"): url = "https://" + url
        host = urlparse(url).netloc or "unknown"
        
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{host}_{timestamp}.seospider"
        filepath = os.path.join(saved_dir, filename)

        try:
            db_path = self.db_engine.db_path
            import shutil
            shutil.copy2(db_path, filepath)
            self.status_var.set(f"  Audit saved manually to {filename}")
            from tkinter import messagebox
            messagebox.showinfo("Saved", f"Audit saved successfully:\\n{filename}")
        except Exception as e:
            self.status_var.set(f"  Error saving audit: {e}")"""

new_func = """    def _save_audit(self):
        if not self.db_engine:
            return
        
        # We must CLOSE the DuckDB connection to release the file lock on Windows before copying.
        db_path = self.db_engine.db_path
        self.db_engine.close()

        saved_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'SavedAudits')
        os.makedirs(saved_dir, exist_ok=True)
        
        from urllib.parse import urlparse
        import datetime
        url = self.url_var.get().strip()
        if not url.startswith("http"): url = "https://" + url
        host = urlparse(url).netloc or "unknown"
        
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{host}_{timestamp}.seospider"
        filepath = os.path.join(saved_dir, filename)

        try:
            import shutil
            shutil.copy2(db_path, filepath)
            
            # Re-open the connection so the UI continues working
            from boost_it.repositories.database import DuckDBStorageEngine
            self.db_engine = DuckDBStorageEngine(db_path, reset=False)
            
            self.status_var.set(f"  Audit saved to {filename}")
            from tkinter import messagebox
            messagebox.showinfo("Saved", f"Audit saved successfully:\\n{filename}")
        except Exception as e:
            # Try to reopen even if it failed
            from boost_it.repositories.database import DuckDBStorageEngine
            self.db_engine = DuckDBStorageEngine(db_path, reset=False)
            
            self.status_var.set(f"  Error saving audit: {e}")
            from tkinter import messagebox
            messagebox.showerror("Error", f"Failed to save audit:\\n{e}")"""

if old_func in text:
    text = text.replace(old_func, new_func)
    with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
        f.write(text)
    print("Successfully patched _save_audit!")
else:
    print("Could not find exact _save_audit string to patch.")
