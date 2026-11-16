import duckdb, os, glob

appdata = os.environ.get('LOCALAPPDATA', '')
dbs = (
    glob.glob(os.path.join(appdata, 'BoostItJunior', '*.duckdb')) +
    glob.glob(os.path.join(appdata, 'BoostItJunior', '*.db'))
)
print('Found DBs:', dbs)
if dbs:
    con = duckdb.connect(dbs[0], read_only=True)
    result = con.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'pages' ORDER BY ordinal_position").fetchall()
    print([r[0] for r in result])
    con.close()
