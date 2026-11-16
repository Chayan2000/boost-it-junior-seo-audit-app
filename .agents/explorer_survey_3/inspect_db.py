import duckdb
con = duckdb.connect("audit_session.duckdb", read_only=True)
tables = con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()
out = []
out.append(f"Tables in audit_session.duckdb: {tables}")
for t in tables:
    tname = t[0]
    count = con.execute(f"SELECT count(*) FROM {tname}").fetchone()[0]
    out.append(f"  Table {tname}: {count} rows")
con.close()

with open(".agents/explorer_survey_3/db_stats.txt", "w") as f:
    f.write("\n".join(out))
