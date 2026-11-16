import duckdb
import os

for path in ["audit_session.duckdb", "dist/audit_session.duckdb", "test_cross_domain_orphan.duckdb"]:
    if os.path.exists(path):
        conn = duckdb.connect(path, read_only=True)
        try:
            c = conn.execute("SELECT count(*) FROM pages").fetchone()[0]
            print(f"{path}: {c} pages, size: {os.path.getsize(path)}")
        except Exception as e:
            print(f"{path}: error {e}")
        conn.close()
