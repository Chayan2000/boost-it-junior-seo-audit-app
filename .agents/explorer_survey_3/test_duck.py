import duckdb
con = duckdb.connect()
con.execute("CREATE TABLE t (id INT);")
for i in range(1200):
    con.execute(f"INSERT INTO t VALUES ({i})")
cur = con.cursor()
cur.execute("SELECT * FROM t")
c1 = cur.fetchmany(1000)
print("c1 len:", len(c1))
c2 = cur.fetchmany(1000)
print("c2 len:", len(c2))
c3 = cur.fetchmany(1000)
print("c3 len:", len(c3), "c3 is:", c3)
