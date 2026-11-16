# measure_timings.py - Direct measurement of UI blocking durations
import os
import sys
import time
import tempfile
import tkinter as tk
from tkinter import ttk

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJECT_ROOT)

from database import DuckDBStorageEngine
from main import App, TAB_COLUMNS, _fmt, _row_tag, HOW_TO_FIX_GUIDES

out_file = os.path.join(os.path.dirname(__file__), "timing_results.txt")

with open(out_file, "w", encoding="utf-8") as out:
    def log(msg):
        out.write(msg + "\n")
        out.flush()

    log("=== BOOST IT JUNIOR UI BLOCKING MEASUREMENTS ===")

    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "measure.duckdb")
    engine = DuckDBStorageEngine(db_path, reset=True)

    log("\n1. Seeding 2,000 pages into DuckDB...")
    for i in range(2000):
        engine.queue_record({
            "url": f"https://example.com/item/{i}",
            "status_code": 200 if i % 10 != 0 else 404,
            "title": f"Page Title {i} with descriptive text for SEO audit testing" if i % 12 != 0 else "",
            "meta_description": f"Meta description for page {i} containing standard text." if i % 8 != 0 else "",
            "h1_count": 1 if i % 6 != 0 else 0,
            "word_count": 250 + (i * 3) % 1000,
            "issue_count": 1 if i % 5 == 0 else 0,
            "issues": "[Error] HTTP 404" if i % 10 == 0 else ("[Warning] Missing meta description" if i % 8 == 0 else ""),
            "title_issue": "Missing Title" if i % 12 == 0 else "",
            "meta_description_issue": "Missing Description" if i % 8 == 0 else "",
            "heading_issue": "Missing H1" if i % 6 == 0 else "",
            "images_without_alt": 1 if i % 7 == 0 else 0,
            "redirect_url": "",
            "is_indexable": i % 10 != 0,
            "canonical": f"https://example.com/item/{i}",
            "meta_robots": "index, follow",
            "lang": "en",
            "has_schema": True,
            "schema_types": "Article",
            "image_assets": [{"url": f"https://example.com/img/{i}.png", "alt": "A", "size_bytes": 1024, "size_str": "1KB", "issue": ""}],
            "links": [],
            "internal_links": []
        })

    # Benchmark stop_and_flush()
    t0 = time.perf_counter()
    engine.stop_and_flush()
    t_flush = (time.perf_counter() - t0) * 1000
    log(f"-> stop_and_flush() (2,000 records batch flush): {t_flush:.2f} ms")

    # Benchmark CHECKPOINT
    t0 = time.perf_counter()
    engine._main_conn.execute("CHECKPOINT")
    t_chk = (time.perf_counter() - t0) * 1000
    log(f"-> DuckDB CHECKPOINT execution: {t_chk:.2f} ms")

    # Tkinter UI benchmark
    root = tk.Tk()
    root.withdraw()

    tree_frame = tk.Frame(root)
    tree = ttk.Treeview(tree_frame, columns=("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"), show="headings")
    tree.tag_configure("ok", background="#000000")
    tree.tag_configure("alt", background="#121214")

    # DuckDB Query 1,000 rows
    conn = engine.get_connection()
    cur = conn.cursor()
    t0 = time.perf_counter()
    cur.execute("SELECT url, status_code, title, title_length, meta_description_length, h1_count, word_count, issue_count FROM pages ORDER BY url ASC LIMIT 1000")
    rows = cur.fetchall()
    t_query = (time.perf_counter() - t0) * 1000
    log(f"\n2. DuckDB SQL Query (LIMIT 1,000 rows): {t_query:.2f} ms")

    # Treeview insert 1,000 rows (item-by-item on main thread)
    t0 = time.perf_counter()
    for idx, r in enumerate(rows):
        vals = tuple(_fmt(v) for v in r)
        tag = "alt" if idx % 2 == 0 else "ok"
        tree.insert("", "end", values=vals, tags=(tag,))
    t_insert = (time.perf_counter() - t0) * 1000
    log(f"-> ttk.Treeview insert 1,000 rows: {t_insert:.2f} ms")

    # Treeview delete 1,000 rows
    t0 = time.perf_counter()
    tree.delete(*tree.get_children())
    t_del = (time.perf_counter() - t0) * 1000
    log(f"-> ttk.Treeview delete 1,000 rows: {t_del:.2f} ms")

    log(f"==> Total _apply_search() main-thread freeze: {t_query + t_insert + t_del:.2f} ms")

    # 3. Badge refresh comparison
    log("\n3. Badge Refresh Computation:")
    t0 = time.perf_counter()
    for tab in ["All Pages", "Issues Only", "Errors", "Warnings", "Notices", "Meta", "Headings", "Images", "Links", "Internal Links", "Technical"]:
        cur.execute("SELECT COUNT(*) FROM pages")
        _ = cur.fetchone()[0]
    cur.execute("SELECT title FROM pages WHERE title != '' AND title IS NOT NULL GROUP BY title HAVING COUNT(id) > 1")
    _ = len(cur.fetchall())
    cur.execute("SELECT meta_description FROM pages WHERE meta_description != '' AND meta_description IS NOT NULL GROUP BY meta_description HAVING COUNT(id) > 1")
    _ = len(cur.fetchall())
    t_14_queries = (time.perf_counter() - t0) * 1000
    log(f"-> 14 individual COUNT queries: {t_14_queries:.2f} ms")

    t0 = time.perf_counter()
    counts = engine.get_badge_counts()
    t_vec = (time.perf_counter() - t0) * 1000
    log(f"-> 1 vectorized scan (get_badge_counts): {t_vec:.2f} ms")

    # 4. Duplicates calculation and Text widget rendering
    log("\n4. Duplicates Panel Calculation (_update_dup_panel):")
    txt = tk.Text(root)
    t0 = time.perf_counter()
    cur.execute("SELECT url, title, meta_description FROM pages")
    by_title = {}
    by_desc = {}
    for r in cur.fetchall():
        u, t, d = r[0], r[1], r[2]
        if t: by_title.setdefault(t, []).append(u)
        if d: by_desc.setdefault(d, []).append(u)
    dup_t = [(t, u) for t, u in by_title.items() if len(u) > 1][:500]
    dup_d = [(d, u) for d, u in by_desc.items() if len(u) > 1][:500]
    for title, urls in dup_t:
        txt.insert("end", f'"{title[:100]}"\n')
        for u in urls:
            txt.insert("end", f"  * {u}\n")
    for desc, urls in dup_d:
        txt.insert("end", f'"{desc[:100]}"\n')
        for u in urls:
            txt.insert("end", f"  * {u}\n")
    t_dup = (time.perf_counter() - t0) * 1000
    log(f"==> Duplicates query + in-memory grouping + Text inserts: {t_dup:.2f} ms")

    # 5. Server logs & Orphan Pages CTE query
    log("\n5. Server Logs & Orphan Pages:")
    log_file = os.path.join(temp_dir, "access.log")
    with open(log_file, "w", encoding="utf-8") as lf:
        for j in range(3000):
            path = f"/item/{j}" if j < 1500 else f"/orphan/{j}"
            lf.write(f'66.249.66.1 - - [10/Sep/2026:12:00:00 +0000] "GET {path} HTTP/1.1" 200 1234 "-" "Googlebot/2.1"\n')

    t0 = time.perf_counter()
    engine.ingest_server_logs(log_file)
    t_ingest = (time.perf_counter() - t0) * 1000
    log(f"-> Ingest 3,000 server log lines: {t_ingest:.2f} ms")

    orphan_query = """
        WITH crawl_paths AS (
            SELECT DISTINCT
                CASE
                    WHEN url LIKE 'http%://%/%' THEN regexp_extract(url, '^https?://[^/]+(/.*)$', 1)
                    WHEN url LIKE 'http%://%' THEN '/'
                    ELSE url
                END AS clean_path
            FROM pages
        )
        SELECT 
            l.path,
            COUNT(*) AS bot_hits,
            MAX(l.status_code) AS status_code,
            MAX(CAST(l.timestamp AS VARCHAR)) AS last_bot_hit,
            MIN(l.bot_name) AS bot_type
        FROM server_logs l
        LEFT JOIN crawl_paths p ON l.path = p.clean_path
        WHERE (l.bot_name LIKE 'Google%' OR l.is_bot = TRUE)
          AND p.clean_path IS NULL
          AND l.status_code = 200
          AND l.path NOT SIMILAR TO '.*\\.(css|js|png|jpg|jpeg|gif|svg|ico|woff|woff2|ttf|eot|webp|avif|pdf|xml|txt|json|mp4|zip)(\\?.*)?$'
        GROUP BY l.path ORDER BY bot_hits DESC LIMIT 1000
    """
    t0 = time.perf_counter()
    cur.execute(orphan_query)
    orphan_rows = cur.fetchall()
    t_orphan = (time.perf_counter() - t0) * 1000
    log(f"==> Orphan Pages heavy CTE query: {t_orphan:.2f} ms (returned {len(orphan_rows)} rows)")

    # 6. Export Operations
    log("\n6. Export Operations (Synchronous):")
    from exporter import export_to_csv, export_to_excel
    csv_out = os.path.join(temp_dir, "export.csv")
    t0 = time.perf_counter()
    export_to_csv(db_path, csv_out)
    t_csv_exp = (time.perf_counter() - t0) * 1000
    log(f"-> export_to_csv (2,000 pages): {t_csv_exp:.2f} ms")

    xlsx_out = os.path.join(temp_dir, "export.xlsx")
    t0 = time.perf_counter()
    export_to_excel(db_path, xlsx_out)
    t_xlsx_exp = (time.perf_counter() - t0) * 1000
    log(f"==> export_to_excel (3 tabs, 2,000 pages + 3,000 logs): {t_xlsx_exp:.2f} ms")

    # Cleanup
    conn.close()
    engine.close()
    root.destroy()
    log("\n=== MEASUREMENTS COMPLETED SUCCESSFULLY ===")

print("Measurement script finished.")
