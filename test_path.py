import duckdb
c = duckdb.connect()
c.execute("CREATE TABLE p AS SELECT 'https://staging.com/about?x=1' as url UNION ALL SELECT 'http://live.com/' as url UNION ALL SELECT 'https://site.com' as url")
res = c.execute("SELECT url, regexp_replace(regexp_replace(url, '^https?://', ''), '^[^/]+', '') as path FROM p").fetchall()
print('Paths:', res)
