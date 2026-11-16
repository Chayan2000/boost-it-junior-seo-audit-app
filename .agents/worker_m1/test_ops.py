import os
import sys
import time
import tempfile
import shutil

print("--- Testing App and Database Operations ---")
import duckdb
conn = duckdb.connect("audit_session.duckdb", read_only=True)
for tbl in ["pages", "image_assets", "link_edges", "server_logs"]:
    try:
        c = conn.execute(f"SELECT count(*) FROM {tbl}").fetchone()[0]
        print(f"Table {tbl}: {c} rows")
    except Exception as e:
        print(f"Table {tbl}: error {e}")
conn.close()

from database import DuckDBStorageEngine
from main import App

# Test headless App instantiation with temp copy of audit_session.duckdb
temp_dir = tempfile.mkdtemp()
temp_db = os.path.join(temp_dir, "test_session.duckdb")
shutil.copy2("audit_session.duckdb", temp_db)

engine = DuckDBStorageEngine(temp_db, reset=False)

app = App()
app.withdraw()
app.db_engine = engine

print("Testing tab switches...")
tabs = ["All Pages", "Internal Links", "Images", "Server Logs", "Duplicates", "Issues Dashboard"]
for tab in tabs:
    t0 = time.perf_counter()
    app._select_tab(tab)
    app.update()
    dt = (time.perf_counter() - t0) * 1000
    print(f"Tab {tab}: {dt:.2f} ms")

print("Testing badge refresh...")
t0 = time.perf_counter()
app._refresh_all_badges(async_mode=False)
app.update()
print(f"Badge refresh (sync): {(time.perf_counter() - t0) * 1000:.2f} ms")

print("Testing duplicates panel...")
t0 = time.perf_counter()
app._update_dup_panel()
app.update()
print(f"Duplicates panel: {(time.perf_counter() - t0) * 1000:.2f} ms")

print("Testing search...")
app._select_tab("All Pages")
app.search_var.set("http")
t0 = time.perf_counter()
app._apply_search()
app.update()
print(f"Search 'http': {(time.perf_counter() - t0) * 1000:.2f} ms")

print("Testing sort...")
tree = app._trees["All Pages"]
t0 = time.perf_counter()
app._sort_tree(tree, "url")
app.update()
print(f"Sort by url: {(time.perf_counter() - t0) * 1000:.2f} ms")

print("Testing finish simulation...")
t0 = time.perf_counter()
app._finish(5, False)
app.update()
print(f"Finish simulation: {(time.perf_counter() - t0) * 1000:.2f} ms")

app.destroy()
engine.close()
print("Done!")
