import csv
import os
import sqlite3
from boost_it.repositories.database import get_connection

try:
    import openpyxl
except ImportError:
    openpyxl = None

FRIENDLY_HEADERS = {
    "url": "URL",
    "status_code": "Status Code",
    "redirect_url": "Redirect URL",
    "title": "Title",
    "title_length": "Title Length",
    "title_issue": "Title Issue",
    "meta_description": "Meta Description",
    "meta_description_length": "Description Length",
    "meta_description_issue": "Description Issue",
    "h1_count": "H1 Count",
    "h1_text": "H1 Text",
    "h2_count": "H2 Count",
    "h3_count": "H3 Count",
    "heading_issue": "Heading Issue",
    "word_count": "Word Count",
    "canonical": "Canonical URL",
    "canonical_status": "Canonical Status",
    "meta_robots": "Meta Robots",
    "x_robots_tag": "X-Robots-Tag",
    "is_indexable": "Indexable",
    "lang": "Lang Attribute",
    "og_title": "OG Title",
    "og_description": "OG Description",
    "og_image": "OG Image",
    "has_schema": "Has Schema",
    "schema_types": "Schema Types",
    "ttfb_ms": "TTFB (ms)",
    "response_time_ms": "Response Time (ms)",
    "compression": "Compression",
    "crawl_depth": "Crawl Depth",
    "issue_count": "Issue Count",
    "issues": "Issues",
}

LOG_HEADERS = {
    "timestamp": "Timestamp",
    "ip_address": "IP Address",
    "method": "Method",
    "status_code": "Status Code",
    "path": "Path",
    "is_bot": "Bot?",
    "bot_name": "Bot Name",
    "user_agent": "User Agent",
}


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "|", "%")

def sanitize_value(val):
    """Sanitize CSV/Excel formula injection (CWE-1236).

    Strips leading whitespace before testing for formula trigger characters,
    which prevents the leading-space bypass. Also covers '|' and '%' prefixes.
    Preserves actual numeric types (int, float) and booleans as-is.
    """
    if val is None:
        return ""
    if isinstance(val, (int, float, bool)):
        return val
    s = str(val)
    stripped = s.lstrip(" \t\r\n")
    if stripped and stripped[0] in _FORMULA_PREFIXES:
        return "'" + s
    return s


def _table_exists(conn, table_name: str) -> bool:
    """Check if a table exists in SQLite or DuckDB connection."""
    try:
        cur = conn.cursor()
        # DuckDB / standard information_schema
        cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = ?", (table_name,))
        row = cur.fetchone()
        if row and row[0] > 0:
            return True
    except Exception:
        pass

    try:
        cur = conn.cursor()
        # SQLite master
        cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
        row = cur.fetchone()
        if row and row[0] > 0:
            return True
    except Exception:
        pass

    return False


def export_to_csv(db_path: str, filepath: str, table_name: str = "pages") -> None:
    """Export pages or specified table from SQLite or DuckDB database to CSV at filepath."""
    # Handle swapped arguments defensively
    if (filepath.endswith(".db") or filepath.endswith(".duckdb")) and db_path.endswith(".csv"):
        db_path, filepath = filepath, db_path

    conn = get_connection(db_path)
    try:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        if not _table_exists(conn, table_name):
            # Table does not exist - write friendly default headers with zero rows
            db_cols = list(FRIENDLY_HEADERS.keys())
            header_row = [FRIENDLY_HEADERS.get(k, k.replace("_", " ").title()) for k in db_cols]
            try:
                with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f)
                    writer.writerow(header_row)
            except PermissionError as pe:
                raise PermissionError(
                    f"Permission denied writing to '{filepath}'. The file may be open in another program (e.g. Microsoft Excel). Please close it and try again."
                ) from pe
            return

        # SEC-SQL-01: Strict identifier whitelist for table names
        allowed_tables = {"pages", "link_edges", "image_assets", "server_logs"}
        if table_name not in allowed_tables:
            raise ValueError(f"Invalid table name for export: {table_name}")

        cur.execute(f"SELECT * FROM {table_name}")
        if not cur.description:
            db_cols = list(FRIENDLY_HEADERS.keys())
        else:
            db_cols = [description[0] for description in cur.description]

        header_row = [FRIENDLY_HEADERS.get(k, k.replace("_", " ").title()) for k in db_cols]

        try:
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(header_row)

                for row in cur:
                    r = dict(row)
                    sanitized_row = [sanitize_value(r.get(c, "")) for c in db_cols]
                    writer.writerow(sanitized_row)
        except PermissionError as pe:
            raise PermissionError(
                f"Permission denied writing to '{filepath}'. The file may be open in another program (e.g. Microsoft Excel). Please close it and try again."
            ) from pe
    except PermissionError:
        raise
    except Exception as e:
        raise e
    finally:
        try:
            conn.close()
        except Exception:
            pass


def export_records_to_csv(filepath: str, headers: list, rows: list) -> None:
    """Export arbitrary rows to CSV with formula injection sanitization and PermissionError handling."""
    try:
        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([sanitize_value(h) for h in headers])
            for row in rows:
                writer.writerow([sanitize_value(v) for v in row])
    except PermissionError as pe:
        raise PermissionError(
            f"Permission denied writing to '{filepath}'. The file may be open in another program (e.g. Microsoft Excel). Please close it and try again."
        ) from pe


def export_records_to_excel(filepath: str, headers: list, rows: list,
                            sheet_title: str = "Audit") -> None:
    """Export the *currently filtered* rows to a formatted .xlsx sheet.

    The old path dumped every column of every page regardless of the tab, filter
    or sort the user was looking at. This writes exactly what the table shows,
    with a frozen header row, an autofilter and readable column widths.
    """
    if openpyxl is None:
        raise ImportError("openpyxl is required for Excel export. Please install openpyxl.")

    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    headers = list(headers or [])
    wb = openpyxl.Workbook()
    ws = wb.active
    safe_title = str(sheet_title or "Audit")
    for ch in r'[]:*?/\\':
        safe_title = safe_title.replace(ch, "-")
    ws.title = safe_title[:31] or "Audit"

    ws.append(headers)
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="18181C")
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = head_font
        cell.fill = head_fill
        cell.alignment = Alignment(vertical="center")

    for row in rows or []:
        ws.append([sanitize_value(v) for v in row])

    ws.freeze_panes = "A2"
    if headers:
        last_col = get_column_letter(len(headers))
        ws.auto_filter.ref = f"A1:{last_col}{max(1, len(rows or []) + 1)}"
        for i, h in enumerate(headers, start=1):
            width = min(60, max(10, len(str(h)) + 4))
            ws.column_dimensions[get_column_letter(i)].width = width

    try:
        wb.save(filepath)
    except PermissionError as pe:
        raise PermissionError(
            f"Permission denied writing to '{filepath}'. The file may be open in another program (e.g. Microsoft Excel). Please close it and try again."
        ) from pe


def export_sitemap(db_path_or_engine, filepath: str, max_urls: int = 50000) -> int:
    """Write an XML sitemap of indexable, self-canonical, 2xx HTML pages.

    Accepts a database path or a storage engine (so a live crawl is not opened
    twice). Returns the number of URLs written, capped at the sitemap protocol
    limit of 50,000 URLs.
    """
    from xml.sax.saxutils import escape

    engine = db_path_or_engine if hasattr(db_path_or_engine, "get_connection") else None
    conn = engine.get_connection() if engine else get_connection(db_path_or_engine)
    try:
        cur = conn.cursor()
        rows = cur.execute("""
            SELECT url, crawled_at
            FROM pages
            WHERE status_code BETWEEN 200 AND 299
              AND is_indexable = TRUE
              AND COALESCE(issues, '') NOT LIKE '%Non-HTML resource%'
              AND COALESCE(canonical_status, '') IN ('Self-Referencing', 'Missing', '')
              AND COALESCE(issues, '') NOT LIKE '%[Orphan]%'
            ORDER BY url
            LIMIT ?
        """, (int(max_urls),)).fetchall()
    finally:
        if engine is None:
            try:
                conn.close()
            except Exception:
                pass

    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for row in rows:
        url = row[0]
        lastmod = ""
        try:
            stamp = row[1]
            if stamp is not None:
                lastmod = f"<lastmod>{str(stamp)[:10]}</lastmod>"
        except Exception:
            lastmod = ""
        lines.append(f"  <url><loc>{escape(str(url))}</loc>{lastmod}</url>")
    lines.append("</urlset>")

    try:
        with open(filepath, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except PermissionError as pe:
        raise PermissionError(
            f"Permission denied writing to '{filepath}'. Close the file if it is open and try again."
        ) from pe
    return len(rows)


def export_to_excel(db_path: str, filepath: str) -> None:
    """Implement streaming multi-tab Excel exporter using openpyxl with write_only=True.
    
    Creates tabs for:
      1. Pages: All crawled pages and metadata
      2. Issues: Pages with issues (issue_count > 0 or issues != '')
      3. Server Logs: Ingested server access logs (if present)
    """
    # Handle swapped arguments defensively
    if (filepath.endswith(".db") or filepath.endswith(".duckdb")) and not db_path.endswith(".xlsx"):
        db_path, filepath = filepath, db_path

    if openpyxl is None:
        raise ImportError("openpyxl is required for Excel export. Please install openpyxl.")

    wb = openpyxl.Workbook(write_only=True)

    conn = get_connection(db_path)
    try:
        conn.row_factory = sqlite3.Row

        # ── 1. Pages Tab ──────────────────────────────────────────────────────
        ws_pages = wb.create_sheet(title="Pages")
        has_pages = _table_exists(conn, "pages")
        if has_pages:
            cur = conn.cursor()
            cur.execute("SELECT * FROM pages")
            cols = [desc[0] for desc in cur.description] if cur.description else list(FRIENDLY_HEADERS.keys())
            header_row = [FRIENDLY_HEADERS.get(k, k.replace("_", " ").title()) for k in cols]
            ws_pages.append(header_row)
            for row in cur:
                r = dict(row)
                ws_pages.append([sanitize_value(r.get(c, "")) for c in cols])
        else:
            cols = list(FRIENDLY_HEADERS.keys())
            ws_pages.append([FRIENDLY_HEADERS.get(k, k) for k in cols])

        # ── 2. Issues Tab ─────────────────────────────────────────────────────
        ws_issues = wb.create_sheet(title="Issues")
        if has_pages:
            cur = conn.cursor()
            cur.execute("SELECT * FROM pages WHERE issue_count > 0 OR issues != ''")
            cols = [desc[0] for desc in cur.description] if cur.description else list(FRIENDLY_HEADERS.keys())
            header_row = [FRIENDLY_HEADERS.get(k, k.replace("_", " ").title()) for k in cols]
            ws_issues.append(header_row)
            for row in cur:
                r = dict(row)
                ws_issues.append([sanitize_value(r.get(c, "")) for c in cols])
        else:
            cols = list(FRIENDLY_HEADERS.keys())
            ws_issues.append([FRIENDLY_HEADERS.get(k, k) for k in cols])

        # ── 3. Server Logs Tab ────────────────────────────────────────────────
        ws_logs = wb.create_sheet(title="Server Logs")
        log_cols = ["timestamp", "ip_address", "method", "status_code", "path", "is_bot", "bot_name", "user_agent"]
        log_header_row = [LOG_HEADERS.get(k, k.replace("_", " ").title()) for k in log_cols]
        ws_logs.append(log_header_row)

        if _table_exists(conn, "server_logs"):
            cur = conn.cursor()
            cur.execute("SELECT timestamp, ip_address, method, status_code, path, is_bot, bot_name, user_agent FROM server_logs ORDER BY id ASC")
            for row in cur:
                r = dict(row)
                ws_logs.append([sanitize_value(r.get(c, "")) for c in log_cols])
    finally:
        try:
            conn.close()
        except Exception:
            pass

    try:
        wb.save(filepath)
    except PermissionError as pe:
        raise PermissionError(
            f"Permission denied writing to '{filepath}'. The file may be open in another program (e.g. Microsoft Excel). Please close it and try again."
        ) from pe
