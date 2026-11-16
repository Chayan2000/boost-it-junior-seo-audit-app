import os
import re

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Rename 'Load' button to 'Saved Crawls'
text = text.replace(
    'self.load_btn = ctk.CTkButton(crawl_inner, text="Load", font=("Segoe UI", 10),',
    'self.load_btn = ctk.CTkButton(crawl_inner, text="Saved Crawls", font=("Segoe UI", 10),'
)
text = text.replace(
    'command=self._load_audit, state="normal")',
    'command=self._show_saved_crawls, state="normal")'
)
# Make width a bit larger if it was 60
text = text.replace(
    'corner_radius=7, width=60, height=36, cursor="hand2",\n                                        command=self._show_saved_crawls, state="normal")',
    'corner_radius=7, width=90, height=36, cursor="hand2",\n                                        command=self._show_saved_crawls, state="normal")'
)

# 2. Replace _save_audit function
old_save_audit = """    def _save_audit(self):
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
            self.status_var.set(f"  Error saving audit: {e}")"""

new_save_audit = """    def _save_audit(self):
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

text = text.replace(old_save_audit, new_save_audit)

# 3. Replace _load_audit and add _show_saved_crawls
old_load_audit = """    def _load_audit(self):
        filepath = filedialog.askopenfilename(
            filetypes=[("Boost It Audit Files", "*.seospider"), ("All Files", "*.*")],
            title="Load Audit"
        )
        if not filepath:
            return

        # Stop current"""

new_load_audit_and_ui = """    def _show_saved_crawls(self):
        saved_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'SavedAudits')
        os.makedirs(saved_dir, exist_ok=True)
        
        popup = ctk.CTkToplevel(self)
        popup.title("Saved Crawls")
        popup.geometry("600x400")
        popup.configure(fg_color=C["bg"])
        popup.grab_set()
        popup.bind("<Escape>", lambda e: popup.destroy())
        
        hdr = tk.Frame(popup, bg=C["sidebar"], height=58)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="Saved Crawls", font=("Segoe UI", 13, "bold"), bg=C["sidebar"], fg=C["text"]).pack(side="left", padx=20, pady=14)
        tk.Button(hdr, text="✕  Close", font=("Segoe UI", 9),
                  bg=C["sidebar"], fg=C["muted"],
                  activebackground=C["card2"], activeforeground=C["text"],
                  relief="flat", cursor="hand2", bd=0,
                  command=popup.destroy).pack(side="right", padx=16)
        
        list_frame = ctk.CTkScrollableFrame(popup, fg_color=C["card"], corner_radius=8)
        list_frame.pack(fill="both", expand=True, padx=16, pady=16)

        def refresh_list():
            for w in list_frame.winfo_children():
                w.destroy()
            
            files = [f for f in os.listdir(saved_dir) if f.endswith(".seospider")]
            files.sort(key=lambda x: os.path.getmtime(os.path.join(saved_dir, x)), reverse=True)
            
            if not files:
                tk.Label(list_frame, text="No saved crawls found.", font=("Segoe UI", 10), bg=C["card"], fg=C["muted"]).pack(pady=20)
                return
                
            for f in files:
                row = tk.Frame(list_frame, bg=C["card2"])
                row.pack(fill="x", pady=4)
                
                size_mb = os.path.getsize(os.path.join(saved_dir, f)) / (1024 * 1024)
                import datetime
                mtime = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(saved_dir, f))).strftime("%Y-%m-%d %H:%M")
                
                info = f"{f}\\n{size_mb:.1f} MB  •  {mtime}"
                tk.Label(row, text=info, font=("Segoe UI", 9), bg=C["card2"], fg=C["text"], justify="left", anchor="w").pack(side="left", padx=10, pady=8)
                
                btn_frame = tk.Frame(row, bg=C["card2"])
                btn_frame.pack(side="right", padx=10, pady=8)
                
                def load_file(filename=f):
                    filepath = os.path.join(saved_dir, filename)
                    popup.destroy()
                    self._do_load_audit(filepath)
                    
                def delete_file(filename=f):
                    filepath = os.path.join(saved_dir, filename)
                    try:
                        os.remove(filepath)
                        refresh_list()
                    except Exception as e:
                        print("Error deleting:", e)
                        
                ctk.CTkButton(btn_frame, text="Load", width=60, font=("Segoe UI", 9), fg_color=C["brand"], text_color="#111114", hover_color=C["brand2"], command=load_file).pack(side="left", padx=4)
                ctk.CTkButton(btn_frame, text="Delete", width=60, font=("Segoe UI", 9), fg_color="#3F3F46", text_color=C["text"], hover_color=C["danger"], command=delete_file).pack(side="left", padx=4)

        refresh_list()

    def _do_load_audit(self, filepath):
        if not filepath:
            return

        # Stop current"""

text = text.replace(old_load_audit, new_load_audit_and_ui)

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
print("Updated main_window.py")
