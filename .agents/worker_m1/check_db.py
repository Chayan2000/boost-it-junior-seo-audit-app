import os
import sys
import time

print("Starting duckdb connection check...")
import duckdb
conn = duckdb.connect("audit_session.duckdb", read_only=True)
count = conn.execute("SELECT count(*) FROM pages").fetchone()[0]
print(f"Pages count in audit_session.duckdb: {count}")
tables = [t[0] for t in conn.execute("SHOW TABLES").fetchall()]
print(f"Tables: {tables}")
conn.close()
print("Check completed successfully.")
