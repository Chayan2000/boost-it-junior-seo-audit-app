import os

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

load_audit_start = -1
for i, line in enumerate(lines):
    if line.startswith('    def _load_audit(self):'):
        load_audit_start = i
        break

if load_audit_start != -1:
    # Find where to stop replacing _load_audit. _load_audit originally stopped at:
    #         # Stop current
    #         self._stop_crawl()
    #         self._clear_audit()
    load_audit_end = load_audit_start
    for i in range(load_audit_start, len(lines)):
        if 'self._clear_audit()' in lines[i]:
            load_audit_end = i + 1
            break
            
    print(f"Replacing from {load_audit_start} to {load_audit_end}")
    
    new_code = """    def _show_saved_crawls(self):
        saved_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior', 'SavedAudits')
        os.makedirs(saved_dir, exist_ok=True)
        
        import customtkinter as ctk
        import tkinter as tk
        popup = ctk.CTkToplevel(self)
        popup.title("Saved Crawls")
        popup.geometry("600x400")
        
        # Determine theme colors from our globals C mapping if possible
        try:
            bg_col = C["bg"]
            sb_col = C["sidebar"]
            c2_col = C["card2"]
            cd_col = C["card"]
            txt_col = C["text"]
            mut_col = C["muted"]
            brand_col = C["brand"]
            brand2_col = C["brand2"]
            danger_col = C["danger"]
        except:
            bg_col = "#09090B"
            sb_col = "#18181B"
            c2_col = "#27272A"
            cd_col = "#18181B"
            txt_col = "#FAFAFA"
            mut_col = "#A1A1AA"
            brand_col = "#3B82F6"
            brand2_col = "#2563EB"
            danger_col = "#EF4444"
            
        popup.configure(fg_color=bg_col)
        popup.grab_set()
        popup.bind("<Escape>", lambda e: popup.destroy())
        
        hdr = tk.Frame(popup, bg=sb_col, height=58)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="Saved Crawls", font=("Segoe UI", 13, "bold"), bg=sb_col, fg=txt_col).pack(side="left", padx=20, pady=14)
        tk.Button(hdr, text="✕  Close", font=("Segoe UI", 9),
                  bg=sb_col, fg=mut_col,
                  activebackground=c2_col, activeforeground=txt_col,
                  relief="flat", cursor="hand2", bd=0,
                  command=popup.destroy).pack(side="right", padx=16)
        
        list_frame = ctk.CTkScrollableFrame(popup, fg_color=cd_col, corner_radius=8)
        list_frame.pack(fill="both", expand=True, padx=16, pady=16)

        def refresh_list():
            for w in list_frame.winfo_children():
                w.destroy()
            
            files = [f for f in os.listdir(saved_dir) if f.endswith(".seospider")]
            files.sort(key=lambda x: os.path.getmtime(os.path.join(saved_dir, x)), reverse=True)
            
            if not files:
                tk.Label(list_frame, text="No saved crawls found.", font=("Segoe UI", 10), bg=cd_col, fg=mut_col).pack(pady=20)
                return
                
            for f in files:
                row = tk.Frame(list_frame, bg=c2_col)
                row.pack(fill="x", pady=4)
                
                size_mb = os.path.getsize(os.path.join(saved_dir, f)) / (1024 * 1024)
                import datetime
                mtime = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(saved_dir, f))).strftime("%Y-%m-%d %H:%M")
                
                info = f"{f}\\n{size_mb:.1f} MB  •  {mtime}"
                tk.Label(row, text=info, font=("Segoe UI", 9), bg=c2_col, fg=txt_col, justify="left", anchor="w").pack(side="left", padx=10, pady=8)
                
                btn_frame = tk.Frame(row, bg=c2_col)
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
                        
                ctk.CTkButton(btn_frame, text="Load", width=60, font=("Segoe UI", 9), fg_color=brand_col, text_color="#111114", hover_color=brand2_col, command=load_file).pack(side="left", padx=4)
                ctk.CTkButton(btn_frame, text="Delete", width=60, font=("Segoe UI", 9), fg_color="#3F3F46", text_color=txt_col, hover_color=danger_col, command=delete_file).pack(side="left", padx=4)

        refresh_list()

    def _do_load_audit(self, filepath):
        if not filepath:
            return

        # Stop current
        self._stop_crawl()
        self._clear_audit()
"""
    
    new_lines = lines[:load_audit_start] + [new_code] + lines[load_audit_end:]
    
    with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as file:
        file.writelines(new_lines)
    print("Successfully replaced _load_audit and inserted _show_saved_crawls!")
else:
    print("Could not find _load_audit")
