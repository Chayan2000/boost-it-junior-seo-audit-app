import os
import sys
import time
import tempfile
import shutil
from unittest.mock import patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

print("Starting test_bench_ops.py...", flush=True)
from database import DuckDBStorageEngine
from main import App

temp_dir = tempfile.mkdtemp()
bench_db = os.path.join(temp_dir, "test_bench.duckdb")
shutil.copy2("audit_session.duckdb", bench_db)

engine = DuckDBStorageEngine(bench_db, reset=False)

with patch("main.DuckDBStorageEngine", return_value=engine):
    app = App()
    app.withdraw()
    app.update()

print("Testing tab switching...", flush=True)
for tab in ["Internal Links", "Images", "Server Logs", "Duplicates", "Issues Dashboard", "All Pages"]:
    t0 = time.perf_counter()
    app._select_tab(tab)
    app.update()
    dt = (time.perf_counter() - t0) * 1000.0
    print(f"  Tab {tab}: {dt:.2f} ms", flush=True)

print("Testing badge refresh sync...", flush=True)
t0 = time.perf_counter()
app._refresh_all_badges(async_mode=False)
app.update()
dt = (time.perf_counter() - t0) * 1000.0
print(f"  Badge refresh sync: {dt:.2f} ms", flush=True)

print("Testing finish simulation...", flush=True)
t0 = time.perf_counter()
app._finish(total=5, stopped=False)
app.update()
dt = (time.perf_counter() - t0) * 1000.0
print(f"  Finish simulation: {dt:.2f} ms", flush=True)

app.destroy()
engine.stop_and_flush()
engine.close()
shutil.rmtree(temp_dir, ignore_errors=True)
print("Completed successfully!", flush=True)
sys.exit(0)
