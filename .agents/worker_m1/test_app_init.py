import os
import sys
import time
import tempfile
import shutil
from unittest.mock import patch

# Fix sys.path for project root
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

print("1. Starting test_app_init.py...", flush=True)
from database import DuckDBStorageEngine

temp_dir = tempfile.mkdtemp()
bench_db = os.path.join(temp_dir, "test_app.duckdb")
print("2. Copying audit_session.duckdb...", flush=True)
shutil.copy2("audit_session.duckdb", bench_db)

print("3. Creating DuckDBStorageEngine on temp copy...", flush=True)
engine = DuckDBStorageEngine(bench_db, reset=False)

print("4. Importing App from main...", flush=True)
from main import App

print("5. Instantiating App with patch...", flush=True)
with patch("main.DuckDBStorageEngine", return_value=engine):
    app = App()
    app.withdraw()
    print("6. Calling app.update()...", flush=True)
    app.update()

print("7. Calling app._select_tab('All Pages')...", flush=True)
app._select_tab("All Pages")
app.update()

print("8. Destroying app...", flush=True)
app.destroy()
engine.stop_and_flush()
engine.close()
shutil.rmtree(temp_dir, ignore_errors=True)
print("9. Completed successfully!", flush=True)
sys.exit(0)
