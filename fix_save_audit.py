import os

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

save_audit_start = -1
for i, line in enumerate(lines):
    if line.startswith('    def _save_audit(self):'):
        save_audit_start = i
        break

if save_audit_start != -1:
    save_audit_end = save_audit_start
    # Find where the next def starts to determine the end of _save_audit
    for i in range(save_audit_start + 1, len(lines)):
        if lines[i].startswith('    def '):
            save_audit_end = i
            break
            
    print(f"Replacing from {save_audit_start} to {save_audit_end}")
    
    new_code = """    def _save_audit(self):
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
            self.status_var.set(f"  Error saving audit: {e}")

"""
    
    new_lines = lines[:save_audit_start] + [new_code] + lines[save_audit_end:]
    
    with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as file:
        file.writelines(new_lines)
    print("Successfully replaced _save_audit!")
else:
    print("Could not find _save_audit")
