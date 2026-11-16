import sqlite3

from boost_it.repositories.page_repository import PageRepository


def _valid_columns(cols) -> set:
    """Column names usable for ORDER BY.

    `cols` is the UI column spec: a list of (header, db_column, width, anchor)
    tuples. Plain strings are accepted too.
    """
    names = set()
    for c in cols or []:
        if isinstance(c, (tuple, list)):
            if len(c) > 1:
                names.add(c[1])
        else:
            names.add(c)
    return names


_ASSET_EXT_RE = r".*\.(css|js|png|jpg|jpeg|gif|svg|ico|woff|woff2|ttf|eot|webp|avif|pdf|xml|txt|json|mp4|zip)(\?.*)?$"


class LogRepository:
    def __init__(self, db_engine):
        self.db = db_engine

    def ingest_server_logs(self, filepath: str, mask_ips: bool = False) -> dict:
        return self.db.ingest_server_logs(filepath, mask_ips)

    def get_server_log_kpis(self) -> dict:
        return self.db.get_server_log_kpis()

    def clear_server_logs(self):
        self.db.clear_server_logs()

    def get_log_subview_query(self, subview: str, q: str, sort_col: str, sort_rev: bool, cols: list, limit: int, offset: int, ignore_limit: bool = False) -> tuple:
        args = []
        limit_clause = "" if ignore_limit else f" LIMIT {int(limit)} OFFSET {int(offset)}"
        order_dir = "DESC" if sort_rev else "ASC"
        valid = _valid_columns(cols)

        if subview == "Orphan Pages":
            page_repo = PageRepository(self.db)
            if not page_repo.has_pages_table():
                return "SELECT CAST('' AS VARCHAR) AS path, 0 AS bot_hits, 0 AS status_code, CAST('' AS VARCHAR) AS last_bot_hit, CAST('' AS VARCHAR) AS bot_type WHERE 1=0", ()

            s_col = sort_col if sort_col in valid else "bot_hits"
            # Same path normalisation as DuckDBStorageEngine.get_orphan_pages so that
            # the sidebar badge and this table always agree (case, query string, trailing slash)
            base = """
                WITH crawl_paths AS (
                    SELECT DISTINCT
                        LOWER(
                            CASE
                                WHEN url LIKE 'http%://%/%' THEN
                                    CASE
                                        WHEN rtrim(split_part(regexp_extract(url, '^https?://[^/]+(/.*)$', 1), '?', 1), '/') = '' THEN '/'
                                        ELSE rtrim(split_part(regexp_extract(url, '^https?://[^/]+(/.*)$', 1), '?', 1), '/')
                                    END
                                WHEN url LIKE 'http%://%' THEN '/'
                                ELSE
                                    CASE
                                        WHEN rtrim(split_part(url, '?', 1), '/') = '' THEN '/'
                                        ELSE rtrim(split_part(url, '?', 1), '/')
                                    END
                            END
                        ) AS clean_path
                    FROM pages
                ),
                normalized_logs AS (
                    SELECT
                        path,
                        LOWER(
                            CASE
                                WHEN rtrim(split_part(path, '?', 1), '/') = '' THEN '/'
                                ELSE rtrim(split_part(path, '?', 1), '/')
                            END
                        ) AS norm_path,
                        bot_name,
                        is_bot,
                        status_code,
                        timestamp
                    FROM server_logs
                )
                SELECT
                    l.path,
                    COUNT(*) AS bot_hits,
                    MAX(l.status_code) AS status_code,
                    MAX(CAST(l.timestamp AS VARCHAR)) AS last_bot_hit,
                    MIN(l.bot_name) AS bot_type
                FROM normalized_logs l
                LEFT JOIN crawl_paths p ON l.norm_path = p.clean_path
                WHERE (l.bot_name LIKE 'Google%' OR l.is_bot = TRUE)
                  AND p.clean_path IS NULL
                  AND l.status_code = 200
                  AND LOWER(l.path) NOT SIMILAR TO '""" + _ASSET_EXT_RE + """'
            """
            where_extra = ""
            if q:
                where_extra = " AND (LOWER(l.path) LIKE ? OR LOWER(l.bot_name) LIKE ?)"
                args.extend([f"%{q}%", f"%{q}%"])
            query = base + where_extra + f" GROUP BY l.path ORDER BY {s_col} {order_dir}" + limit_clause
            return query, tuple(args)

        elif subview == "Googlebot Hits":
            s_col = sort_col if sort_col in valid else "id"
            base = "SELECT CAST(timestamp AS VARCHAR) AS timestamp, bot_name, method, status_code, path, ip_address, size_bytes FROM server_logs WHERE bot_name LIKE 'Google%'"
            if q:
                base += " AND (LOWER(path) LIKE ? OR LOWER(ip_address) LIKE ? OR LOWER(bot_name) LIKE ? OR CAST(status_code AS VARCHAR) LIKE ?)"
                args.extend([f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%"])
            query = base + f" ORDER BY {s_col} {order_dir}" + limit_clause
            return query, tuple(args)

        else:  # All Log Entries
            s_col = sort_col if sort_col in valid else "id"
            base = "SELECT CAST(timestamp AS VARCHAR) AS timestamp, ip_address, method, status_code, path, is_bot, bot_name, user_agent FROM server_logs WHERE 1=1"
            if q:
                base += " AND (LOWER(path) LIKE ? OR LOWER(ip_address) LIKE ? OR LOWER(user_agent) LIKE ? OR LOWER(bot_name) LIKE ? OR CAST(status_code AS VARCHAR) LIKE ?)"
                args.extend([f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%"])
            query = base + f" ORDER BY {s_col} {order_dir}" + limit_clause
            return query, tuple(args)

    def fetch_logs_for_subview(self, subview: str, q: str, sort_col: str, sort_rev: bool, cols: list, limit: int, offset: int) -> list:
        try:
            query, args = self.get_log_subview_query(subview, q, sort_col, sort_rev, cols, limit, offset, ignore_limit=False)
            conn = self.db.get_connection()
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(query, args)
            return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            print("LogRepository.fetch_logs_for_subview ERROR:", e)
            return []
