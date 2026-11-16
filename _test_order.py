import os
import tempfile
import tkinter as tk
from main import App
from database import DuckDBStorageEngine

temp_dir = tempfile.mkdtemp()
db_path = os.path.join(temp_dir, "test.duckdb")
db = DuckDBStorageEngine(db_path, reset=True)
db.save_page({
    "url": "https://example.com/p1",
    "status_code": 404,
    "title": "Page 1",
    "issue_count": 1,
    "issues": "[Error] HTTP 404"
})
db.save_page({
    "url": "https://example.com/p2",
    "status_code": 200,
    "title": "Page 2",
    "issue_count": 1,
    "issues": "[Warning] Missing meta description"
})
db.stop_and_flush()

app = App()
app.withdraw()
app.db_engine = db
app._select_tab("Issues Dashboard")
app._update_issues_dashboard(async_mode=False, force=True)

# Monkey-patch the proposed _filter_issue_cards to verify
def new_filter(self):
    q = (self._issue_search_var.get() or "").lower().strip()
    cat = self._active_issue_cat
    sev = self._active_issue_sev

    for grp in self._issue_group_headers.values():
        grp["header"].pack_forget()
    for item in self._issue_cards_data:
        item["frame"].pack_forget()

    for sev_key in ["Error", "Warning", "Notice"]:
        if sev_key not in self._issue_group_headers:
            continue
        grp = self._issue_group_headers[sev_key]
        matching = []
        for item in self._issue_cards_data:
            if item["sev"] != sev_key:
                continue
            match_cat = (cat == "All" or item["cat"] == cat)
            match_sev = (sev is None or item["sev"] == sev)
            match_q = (not q or q in item["text"].lower())
            if match_cat and match_sev and match_q:
                matching.append(item)
        if matching:
            grp["header"].pack(fill="x", pady=(14, 4))
            grp["label"].configure(text=f"{grp['title']} ({len(matching)})")
            for item in matching:
                item["frame"].pack(fill="x", pady=3)

App._filter_issue_cards = new_filter

slaves_initial = app._issues_scroll.pack_slaves()
err_header = app._issue_group_headers["Error"]["header"]
warn_header = app._issue_group_headers["Warning"]["header"]

# Filter to Warning
app._toggle_issue_severity("Warning")
slaves_warn = app._issues_scroll.pack_slaves()
print("Filtered to Warning, first slave is Warning header?", slaves_warn[0] == warn_header)

# Reset to All
app._toggle_issue_severity("Warning")
slaves_all = app._issues_scroll.pack_slaves()
print("Reset to All, first slave is Error header?", slaves_all[0] == err_header)
print("Order matches initial?", slaves_all == slaves_initial)

print("Initial slaves:", slaves_initial)
print("Post-reset slaves:", slaves_all)

app.destroy()
db.close()
