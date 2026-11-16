import duckdb
con = duckdb.connect()
con.execute("CREATE TABLE t (id INT);")
for i in range(5):
    con.execute(f"INSERT INTO t VALUES ({i})")
cur = con.cursor()
cur.execute("SELECT * FROM t")
r1 = cur.fetchmany(2)
r2 = cur.fetchmany(2)
r3 = cur.fetchmany(2)
r4 = cur.fetchmany(2)
with open(".agents/explorer_survey_3/fetch_out.txt", "w") as f:
    f.write(f"r1: {r1}\nr2: {r2}\nr3: {r3}\nr4: {r4}\n")
