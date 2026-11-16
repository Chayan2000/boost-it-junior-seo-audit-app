with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Make sure we don't apply it multiple times
if 'def _export_csv_internal' not in text:
    text = text.replace('    def _export_csv(self, target_filepath: str = None):', '    def _export_csv_internal(self, target_filepath: str = None):')

    new_method = """    def _export_csv(self, target_filepath: str = None):
        tab = self._active
        tree = None
        if tab == "Server Logs":
            sub_name = self.log_subview_var.get()
            tree = self._log_sub_trees.get(sub_name)
        elif tab != "Duplicates" and tab != "Issues Dashboard":
            tree = self._trees.get(tab)
            
        if tree and not target_filepath:
            checked_iids = [child for child in tree.get_children() if tree.item(child, "text") == "☑"]
            if checked_iids:
                import tkinter as tk
                menu = tk.Menu(self, tearoff=0, bg="#27272A", fg="#FAFAFA",
                               activebackground="#3F3F46", activeforeground="#FFFFFF",
                               font=("Segoe UI", 9))
                menu.add_command(label=f"Export Selected ({len(checked_iids)})", command=lambda: self._export_checked_rows(tree, checked_iids))
                menu.add_command(label="Export All", command=lambda: self._export_csv_internal(target_filepath))
                menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
                return
                
        self._export_csv_internal(target_filepath)

    def _export_csv_internal"""

    text = text.replace('    def _export_csv_internal', new_method)

    with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
        f.write(text)
    print("Patch applied successfully.")
else:
    print("Already patched.")
