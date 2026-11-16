import os
import shutil
import tempfile
import duckdb

source_db = "audit_session.duckdb"
print("Source db exists:", os.path.exists(source_db), "size:", os.path.getsize(source_db) if os.path.exists(source_db) else 0)

temp_dir = tempfile.mkdtemp()
temp_db = os.path.join(temp_dir, "test.duckdb")
shutil.copy2(source_db, temp_db)
print("Copied to temp:", temp_db)

conn = duckdb.connect(temp_db)
tables = [t[0] for t in conn.execute("SHOW TABLES").fetchall()]
print("Tables:", tables)
if "pages" in tables:
    count = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    print("Page count:", count)
conn.close()
print("Success!")
