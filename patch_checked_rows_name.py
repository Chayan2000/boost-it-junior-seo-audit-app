import os

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

old_func = """    def _export_checked_rows(self, tree, iids):
        fp = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile="Checked_Rows.csv",
            title="Export Checked Rows"
        )
        if not fp: return
        headers = [tree.heading(col)["text"] for col in tree["columns"]]
        rows = [tree.item(iid, "values") for iid in iids]
        export_records_to_csv(fp, headers, rows)
        messagebox.showinfo("Success", f"Exported {len(rows)} checked rows successfully.")"""

new_func = """    def _export_checked_rows(self, tree, iids):
        tab = getattr(self, "_active", "Selected")
        suggested = tab.replace(" ", "_")
        fp = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"{suggested}_Selected.csv",
            title=f"Export Selected Rows ({tab})"
        )
        if not fp: return
        headers = [tree.heading(col)["text"] for col in tree["columns"]]
        rows = [tree.item(iid, "values") for iid in iids]
        export_records_to_csv(fp, headers, rows)
        messagebox.showinfo("Success", f"Exported {len(rows)} selected rows successfully.")"""

if old_func in text:
    text = text.replace(old_func, new_func)
    with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
        f.write(text)
    print("Successfully patched _export_checked_rows!")
else:
    print("Could not find exact _export_checked_rows string to patch.")
