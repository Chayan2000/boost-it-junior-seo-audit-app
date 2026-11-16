# bench_ui_blocks.py - Benchmark main-thread blocking operations
import os
import sys
import time
import tempfile
import tkinter as tk
from tkinter import ttk

# Add project root to sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJECT_ROOT)

from database import DuckDBStorageEngine
from main import App, TAB_COLUMNS, _fmt, _row_tag

def run_benchmarks():
    print("=== STARTING UI BLOCKING BENCHMARKS ===")
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "bench_session.duckdb")
    engine = DuckDBStorageEngine(db_path, reset=True)

    # 1. Populate mock pages
    print("\n1. Populating 2,000 mock crawled pages...")
    for i in range(2000):
        engine.queue_record({
            "url": f"https://example.com/page/{i}",
            "status_code": 200 if i % 10 != 0 else (404 if i % 20 == 0 else 500),
            "title": f"Page Title Number {i} with some extra keywords for testing length" if i % 15 != 0 else "",
            "meta_description": f"Meta description for page {i} containing standard SEO description text." if i % 12 != 0 else "",
            "h1_count": 1 if i % 8 != 0 else (0 if i % 16 == 0 else 2),
            "word_count": 150 + (i * 7) % 1500,
            "issue_count": 1 if i % 5 == 0 else (3 if i % 10 == 0 else 0),
            "issues": "[Error] HTTP 404; [Warning] Missing H1" if i % 20 == 0 else ("[Warning] Missing meta description" if i % 12 == 0 else ""),
            "title_issue": "Missing Title" if i % 15 == 0 else "",
            "meta_description_issue": "Missing Meta Description" if i % 12 == 0 else "",
            "heading_issue": "Missing H1" if i % 16 == 0 else "",
            "images_without_alt": 2 if i % 7 == 0 else 0,
            "redirect_url": f"https://example.com/dest/{i}" if i % 25 == 0 else "",
            "is_indexable": i % 10 != 0,
            "canonical": f"https://example.com/page/{i}",
            "meta_robots": "index, follow" if i % 10 != 0 else "noindex",
            "lang": "en",
            "has_schema": i % 2 == 0,
            "schema_types": "Article, Organization" if i % 2 == 0 else "",
            "image_assets": [
                {"url": f"https://example.com/img/{i}_1.png", "alt": "Logo", "size_bytes": 15000, "size_str": "15 KB", "issue": ""},
                {"url": f"https://example.com/img/{i}_2.png", "alt": "", "size_bytes": 350000, "size_str": "341 KB", "issue": "Large (>200KB); Missing Alt"}
            ],
            "links": [
                {"url": f"https://example.com/page/{(i+1)%2000}", "status_code": 200, "redirect_url": ""}
            ],
            "internal_links": [
                {"source_url": f"https://example.com/page/{i}", "target_url": f"https://example.com/page/{(i+1)%2000}", "anchor_text": f"Link to {(i+1)%2000}", "rel": ""}
            ]
        })

    # Benchmark stop_and_flush on calling thread
    t0 = time.perf_counter()
    engine.stop_and_flush()
    t_flush = (time.perf_counter() - t0) * 1000
    print(f"-> engine.stop_and_flush() took: {t_flush:.2f} ms")

    # Benchmark CHECKPOINT on calling thread
    t0 = time.perf_counter()
    engine._main_conn.execute("CHECKPOINT")
    t_chk = (time.perf_counter() - t0) * 1000
    print(f"-> CHECKPOINT took: {t_chk:.2f} ms")

    # Initialize Tkinter root for UI benchmarks
    root = tk.Tk()
    root.withdraw()

    # 2. Benchmark ttk.Treeview batch insert vs item-by-item insert
    tree_frame = tk.Frame(root)
    tree = ttk.Treeview(tree_frame, columns=("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"), show="headings")
    tree.tag_configure("ok", background="#000000")
    tree.tag_configure("alt", background="#121214")
    tree.tag_configure("err", background="#201010")

    # Fetch 1000 rows from duckdb
    conn = engine.get_connection()
    cur = conn.cursor()
    t0 = time.perf_counter()
    cur.execute("SELECT url, status_code, title, title_length, meta_description_length, h1_count, word_count, issue_count FROM pages ORDER BY url ASC LIMIT 1000")
    db_rows = cur.fetchall()
    t_query = (time.perf_counter() - t0) * 1000
    print(f"\n2. DuckDB query (1,000 rows SELECT + ORDER BY) took: {t_query:.2f} ms")

    # Measure tree.insert for 1000 rows (as currently done in _apply_search)
    t0 = time.perf_counter()
    for idx, r in enumerate(db_rows):
        vals = tuple(_fmt(v) for v in r)
        tag = "alt" if idx % 2 == 0 else "ok"
        tree.insert("", "end", values=vals, tags=(tag,))
    t_insert_1000 = (time.perf_counter() - t0) * 1000
    print(f"-> ttk.Treeview item-by-item insert (1,000 rows) took: {t_insert_1000:.2f} ms")

    # Measure tree.delete
    t0 = time.perf_counter()
    tree.delete(*tree.get_children())
    t_delete_1000 = (time.perf_counter() - t0) * 1000
    print(f"-> ttk.Treeview delete(*children) took: {t_delete_1000:.2f} ms")

    total_apply_search = t_query + t_insert_1000 + t_delete_1000
    print(f"==> Total synchronous _apply_search() main-thread freeze: {total_apply_search:.2f} ms")

    # 3. Benchmark Badge Count Computation: 15 separate queries vs 1 vectorized query
    print("\n3. Badge Count Calculation:")
    # Simulate main.py loop of 15 queries:
    t0 = time.perf_counter()
    # 10 tab queries + 2 duplicate queries + 1 orphan query
    for tab in ["All Pages", "Issues Only", "Errors", "Warnings", "Notices", "Meta", "Headings", "Images", "Links", "Internal Links", "Technical"]:
        cur.execute(f"SELECT COUNT(*) FROM pages")
        _ = cur.fetchone()[0]
    cur.execute("SELECT title FROM pages WHERE title != '' AND title IS NOT NULL GROUP BY title HAVING COUNT(id) > 1")
    _ = len(cur.fetchall())
    cur.execute("SELECT meta_description FROM pages WHERE meta_description != '' AND meta_description IS NOT NULL GROUP BY meta_description HAVING COUNT(id) > 1")
    _ = len(cur.fetchall())
    t_multi_query = (time.perf_counter() - t0) * 1000
    print(f"-> 14 individual badge queries took: {t_multi_query:.2f} ms")

    # Vectorized query in database.py
    t0 = time.perf_counter()
    vec_counts = engine.get_badge_counts()
    t_vec = (time.perf_counter() - t0) * 1000
    print(f"-> Single vectorized engine.get_badge_counts() took: {t_vec:.2f} ms")

    # 4. Benchmark Duplicates Panel: full scan + text formatting
    print("\n4. Duplicates Panel Calculation (_update_dup_panel):")
    txt_widget = tk.Text(root)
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
        txt_widget.insert("end", f'"{title[:100]}"\n', "val")
        for u in urls:
            txt_widget.insert("end", f"  * {u}\n", "url")
    for desc, urls in dup_d:
        txt_widget.insert("end", f'"{desc[:100]}"\n', "val")
        for u in urls:
            txt_widget.insert("end", f"  * {u}\n", "url")
    t_dup = (time.perf_counter() - t0) * 1000
    print(f"==> Duplicates scan + text widget inserts took: {t_dup:.2f} ms")

    # 5. Ingest mock server logs and benchmark Orphan Pages CTE join
    print("\n5. Server Logs & Orphan Pages CTE Query:")
    # Ingest 5,000 log lines
    log_file = os.path.join(temp_dir, "access.log")
    with open(log_file, "w", encoding="utf-8") as lf:
        for j in range(5000):
            status = 200 if j % 10 != 0 else 404
            bot = "Googlebot/2.1" if j % 2 == 0 else "Mozilla/5.0"
            path = f"/page/{j}" if j < 2500 else f"/orphan_page_{j}"
            lf.write(f'66.249.66.1 - - [10/Sep/2026:12:00:00 +0000] "GET {path} HTTP/1.1" {status} 1234 "-" "{bot}"\n')

    t0 = time.perf_counter()
    engine.ingest_server_logs(log_file)
    t_ingest = (time.perf_counter() - t0) * 1000
    print(f"-> engine.ingest_server_logs(5,000 lines) took: {t_ingest:.2f} ms")

    # Benchmark Orphan Pages query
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
    print(f"==> Orphan Pages heavy CTE query took: {t_orphan:.2f} ms (found {len(orphan_rows)} orphans)")

    # 6. Benchmark Export Operations
    print("\n6. Synchronous Export Operations:")
    from exporter import export_to_csv, export_to_excel
    csv_out = os.path.join(temp_dir, "export.csv")
    t0 = time.perf_counter()
    export_to_csv(db_path, csv_out)
    t_csv_exp = (time.perf_counter() - t0) * 1000
    print(f"-> export_to_csv (2,000 pages) took: {t_csv_exp:.2f} ms")

    xlsx_out = os.path.join(temp_dir, "export.xlsx")
    t0 = time.perf_counter()
    export_to_excel(db_path, xlsx_out)
    t_xlsx_exp = (time.perf_counter() - t0) * 1000
    print(f"==> export_to_excel (3 tabs, 2,000 pages + logs) took: {t_xlsx_exp:.2f} ms")

    conn.close()
    engine.close()
    root.destroy()
    print("\n=== BENCHMARKS COMPLETED ===")

if __name__ == "__main__":
    run_benchmarks()
