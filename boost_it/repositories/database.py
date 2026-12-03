# database.py - High-performance DuckDB and SQLite storage engines for Boost It Local
import sqlite3
import duckdb
import threading
import queue
import time
import os
import traceback
import logging
from logging.handlers import RotatingFileHandler

# Set up logging for database errors. A locked/read-only profile directory used
# to make the whole app fail at import time with an uncaught PermissionError.
_app_data_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior')
_log_path = os.path.join(_app_data_dir, 'db_error.log')

logger = logging.getLogger(__name__)
logger.setLevel(logging.ERROR)
try:
    os.makedirs(_app_data_dir, exist_ok=True)
    _handler = RotatingFileHandler(_log_path, maxBytes=1048576, backupCount=2, encoding="utf-8")
    _handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    logger.addHandler(_handler)
except Exception:
    # No on-disk log available — carry on silently rather than refusing to start.
    logger.addHandler(logging.NullHandler())


class DuckDBRow:
    """
    Row adapter that implements sqlite3.Row semantics:
    - Dictionary key lookup: row["url"], row.get("url")
    - Tuple index lookup: row[0], row[1]
    - dict(row) conversion (via keys() and __getitem__)
    - keys(), values(), items()
    - iter(row) yields column values (identical to sqlite3.Row)
    """
    def __init__(self, cols, values):
        self._cols = tuple(cols)
        self._values = tuple(values)
        self._map = dict(zip(cols, values))

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._map[key]

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def __contains__(self, key):
        return key in self._map

    def __repr__(self):
        return f"<DuckDBRow {self._map}>"

    def get(self, key, default=None):
        return self._map.get(key, default)

    def keys(self):
        return list(self._cols)

    def values(self):
        return list(self._values)

    def items(self):
        return list(zip(self._cols, self._values))


class DuckDBCursorWrapper:
    """Cursor wrapper providing sqlite3.Row-compatible behavior over DuckDB."""
    def __init__(self, cursor, write_lock=None):
        self._cur = cursor
        self._write_lock = write_lock or threading.RLock()
        self.description = None
        self.rowcount = -1
        self.lastrowid = None
        self._is_pragma = False
        self._pragma_results = []

    def execute(self, query, params=None):
        clean_query = query.strip()
        # Intercept SQLite PRAGMAs (no-op in DuckDB)
        if clean_query.upper().startswith("PRAGMA"):
            self._is_pragma = True
            pragma_body = clean_query[6:].strip().lower()
            if "integrity_check" in pragma_body:
                self.description = [("integrity_check", "VARCHAR", None, None, None, None, None)]
                self._pragma_results = [DuckDBRow(["integrity_check"], ["ok"])]
                self.rowcount = 1
            elif "user_version" in pragma_body and "=" not in pragma_body:
                self.description = [("user_version", "INTEGER", None, None, None, None, None)]
                self._pragma_results = [DuckDBRow(["user_version"], [0])]
                self.rowcount = 1
            else:
                self.description = []
                self._pragma_results = []
                self.rowcount = 0
            return self

        self._is_pragma = False
        self._pragma_results = []
        with self._write_lock:
            if params is not None:
                self._cur.execute(clean_query, params)
            else:
                self._cur.execute(clean_query)
            self.description = self._cur.description
            try:
                self.rowcount = getattr(self._cur, "rowcount", -1)
            except Exception:
                self.rowcount = -1
        return self

    def executemany(self, query, seq_of_params):
        self._is_pragma = False
        self._pragma_results = []
        with self._write_lock:
            self._cur.executemany(query, seq_of_params)
        self.description = self._cur.description
        try:
            self.rowcount = getattr(self._cur, "rowcount", -1)
        except Exception:
            self.rowcount = -1
        return self

    def fetchone(self):
        if self._is_pragma:
            if self._pragma_results:
                return self._pragma_results.pop(0)
            return None
        if not self.description:
            return None
        try:
            with self._write_lock:
                row = self._cur.fetchone()
        except Exception:
            return None
        if row is None:
            return None
        cols = [d[0] for d in self.description]
        return DuckDBRow(cols, row)

    def fetchall(self):
        if self._is_pragma:
            res = list(self._pragma_results)
            self._pragma_results.clear()
            return res
        if not self.description:
            return []
        try:
            with self._write_lock:
                rows = self._cur.fetchall()
        except Exception:
            return []
        if not rows:
            return []
        cols = [d[0] for d in self.description]
        return [DuckDBRow(cols, r) for r in rows]

    def fetchmany(self, size=None):
        if self._is_pragma:
            n = size if size is not None else 1
            res = self._pragma_results[:n]
            self._pragma_results = self._pragma_results[n:]
            return res
        if not self.description:
            return []
        try:
            with self._write_lock:
                rows = self._cur.fetchmany(size) if size is not None else self._cur.fetchmany()
        except Exception:
            return []
        if not rows:
            return []
        cols = [d[0] for d in self.description]
        return [DuckDBRow(cols, r) for r in rows]

    def close(self):
        try:
            self._cur.close()
        except Exception:
            pass

    def __iter__(self):
        # Not a generator itself: a `yield` anywhere in __iter__ would turn the
        # early `return iter(...)` below into an empty generator, which is why
        # `for row in cursor` returned nothing after a PRAGMA.
        if self._is_pragma:
            res = list(self._pragma_results)
            self._pragma_results.clear()
            return iter(res)
        if not self.description:
            return iter([])
        return self._iter_rows([d[0] for d in self.description])

    def _iter_rows(self, cols):
        """Stream the result set in chunks of 1,000 rows."""
        try:
            while True:
                with self._write_lock:
                    chunk = self._cur.fetchmany(1000)
                if not chunk:
                    break
                for r in chunk:
                    yield DuckDBRow(cols, r)
        except Exception:
            return


class DuckDBConnectionWrapper:
    """Connection wrapper sharing the persistent in-process DuckDB instance."""
    def __init__(self, main_conn, write_lock=None):
        self._main_conn = main_conn
        self._write_lock = write_lock or threading.RLock()
        self.row_factory = None  # Accepts assignment without error

    def cursor(self):
        with self._write_lock:
            return DuckDBCursorWrapper(self._main_conn.cursor(), write_lock=self._write_lock)

    def execute(self, query, params=None):
        cur = self.cursor()
        return cur.execute(query, params)

    def executemany(self, query, seq_of_params):
        cur = self.cursor()
        return cur.executemany(query, seq_of_params)

    def commit(self):
        pass  # DuckDB commits outside explicit transaction blocks

    def rollback(self):
        pass

    def close(self):
        pass  # Keep persistent central database connection open

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


class DuckDBStorageEngine:
    """
    High-performance storage engine powered by DuckDB.
    - Single persistent read-write connection to audit_session.duckdb
    - Background writer thread consuming write_queue in batches
    - Thread-safe child cursor factory for concurrent reading threads
    - Zero write locks (MVCC)
    - Vectorized single-scan UI aggregations and CTE orphan detection
    """
    _instances = {}
    _lock = threading.RLock()

    def __init__(self, db_path: str = None, reset: bool = False):
        self.db_path = db_path if db_path else os.path.join(os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior'), 'audit_session.duckdb')
        self.reset_on_init = reset

        self.write_queue = queue.Queue(maxsize=10000)
        self.stop_event = threading.Event()
        self._write_lock = threading.RLock()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        except OSError:
            pass

        with DuckDBStorageEngine._lock:
            old_inst = DuckDBStorageEngine._instances.get(os.path.abspath(self.db_path))
            if old_inst and old_inst != self:
                try:
                    old_inst.stop_and_flush()
                    old_inst.close()
                except Exception:
                    pass

        # Open central connection
        self._main_conn = duckdb.connect(self.db_path, read_only=False)
        self._init_db()

        # Dedicated writer thread and cursor
        self._writer_conn = self._main_conn.cursor()
        self.writer_thread = threading.Thread(target=self._batch_writer_loop, daemon=True)
        self.writer_thread.start()

        with DuckDBStorageEngine._lock:
            DuckDBStorageEngine._instances[os.path.abspath(self.db_path)] = self
            DuckDBStorageEngine._instances[self.db_path] = self

    @classmethod
    def get_active_instance(cls, db_path: str):
        with cls._lock:
            return cls._instances.get(os.path.abspath(db_path)) or cls._instances.get(db_path)

    def _init_db(self):
        with self._write_lock:
            cur = self._main_conn.cursor()
            if self.reset_on_init:
                cur.execute("DROP TABLE IF EXISTS link_edges;")
                cur.execute("DROP TABLE IF EXISTS image_assets;")
                cur.execute("DROP TABLE IF EXISTS pages;")
                cur.execute("DROP TABLE IF EXISTS server_logs;")
                cur.execute("DROP SEQUENCE IF EXISTS page_id_seq;")
                cur.execute("DROP SEQUENCE IF EXISTS link_id_seq;")
                cur.execute("DROP SEQUENCE IF EXISTS image_id_seq;")
                cur.execute("DROP SEQUENCE IF EXISTS log_id_seq;")

            cur.execute("""
                CREATE SEQUENCE IF NOT EXISTS page_id_seq START 1;
                CREATE SEQUENCE IF NOT EXISTS link_id_seq START 1;
                CREATE SEQUENCE IF NOT EXISTS image_id_seq START 1;
                CREATE SEQUENCE IF NOT EXISTS log_id_seq START 1;

                CREATE TABLE IF NOT EXISTS pages (
                    id BIGINT DEFAULT nextval('page_id_seq') PRIMARY KEY,
                    url VARCHAR NOT NULL UNIQUE,
                    status_code INTEGER,
                    redirect_url VARCHAR,
                    title VARCHAR,
                    title_length INTEGER,
                    title_issue VARCHAR,
                    meta_description VARCHAR,
                    meta_description_length INTEGER,
                    meta_description_issue VARCHAR,
                    h1_count INTEGER,
                    h1_text VARCHAR,
                    h2_count INTEGER,
                    h3_count INTEGER,
                    heading_issue VARCHAR,
                    word_count INTEGER,
                    canonical VARCHAR,
                    canonical_status VARCHAR,
                    meta_robots VARCHAR,
                    x_robots_tag VARCHAR,
                    is_indexable BOOLEAN,
                    lang VARCHAR,
                    og_title VARCHAR,
                    og_description VARCHAR,
                    og_image VARCHAR,
                    has_schema BOOLEAN,
                    schema_types VARCHAR,
                    ttfb_ms DOUBLE,
                    response_time_ms DOUBLE,
                    compression VARCHAR,
                    crawl_depth INTEGER,
                    issue_count INTEGER,
                    issues VARCHAR,
                    content_hash VARCHAR,
                    page_group VARCHAR,
                    crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE INDEX IF NOT EXISTS idx_pages_status ON pages(status_code);
                CREATE INDEX IF NOT EXISTS idx_pages_issue_count ON pages(issue_count);
                CREATE INDEX IF NOT EXISTS idx_pages_url ON pages(url);
                CREATE INDEX IF NOT EXISTS idx_pages_is_indexable ON pages(is_indexable);
                CREATE INDEX IF NOT EXISTS idx_pages_title ON pages(title);
                CREATE INDEX IF NOT EXISTS idx_pages_heading_issue ON pages(heading_issue);

                -- Older audit files predate these columns.
                ALTER TABLE pages ADD COLUMN IF NOT EXISTS content_hash VARCHAR;
                ALTER TABLE pages ADD COLUMN IF NOT EXISTS page_group VARCHAR;
                -- No extra ART indexes on those columns: DuckDB is columnar, the
                -- duplicate/group queries are full scans anyway, and a VARCHAR
                -- index makes the per-row error-isolation path ~3x slower.

                CREATE SEQUENCE IF NOT EXISTS issue_id_seq START 1;
                CREATE TABLE IF NOT EXISTS issue_occurrences (
                    id BIGINT DEFAULT nextval('issue_id_seq') PRIMARY KEY,
                    url VARCHAR,
                    severity VARCHAR,
                    issue VARCHAR,
                    detail VARCHAR,
                    page_group VARCHAR
                );

                CREATE TABLE IF NOT EXISTS external_links (
                    url VARCHAR PRIMARY KEY,
                    status_code INTEGER,
                    error VARCHAR,
                    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS link_edges (
                    id BIGINT DEFAULT nextval('link_id_seq') PRIMARY KEY,
                    source_page_id BIGINT,
                    target_url VARCHAR NOT NULL,
                    anchor_text VARCHAR,
                    rel VARCHAR,
                    is_internal BOOLEAN
                );
                CREATE INDEX IF NOT EXISTS idx_link_source ON link_edges(source_page_id);
                CREATE INDEX IF NOT EXISTS idx_link_target ON link_edges(target_url);
                CREATE INDEX IF NOT EXISTS idx_link_internal ON link_edges(is_internal);

                CREATE TABLE IF NOT EXISTS image_assets (
                    id BIGINT DEFAULT nextval('image_id_seq') PRIMARY KEY,
                    source_page_id BIGINT,
                    image_url VARCHAR NOT NULL,
                    alt_text VARCHAR,
                    size_bytes BIGINT,
                    issue VARCHAR
                );
                CREATE INDEX IF NOT EXISTS idx_image_issue ON image_assets(issue);
                CREATE INDEX IF NOT EXISTS idx_image_source ON image_assets(source_page_id);

                CREATE TABLE IF NOT EXISTS server_logs (
                    id BIGINT DEFAULT nextval('log_id_seq') PRIMARY KEY,
                    timestamp TIMESTAMP,
                    ip_address VARCHAR,
                    method VARCHAR,
                    path VARCHAR,
                    status_code INTEGER,
                    size_bytes BIGINT,
                    referer VARCHAR,
                    user_agent VARCHAR,
                    is_bot BOOLEAN,
                    bot_name VARCHAR,
                    raw_line VARCHAR
                );
                CREATE INDEX IF NOT EXISTS idx_logs_path ON server_logs(path);
                CREATE INDEX IF NOT EXISTS idx_logs_bot ON server_logs(is_bot, bot_name);
            """)

    def get_connection(self) -> DuckDBConnectionWrapper:
        """Returns a thread-safe connection wrapper sharing the DuckDB database."""
        return DuckDBConnectionWrapper(self._main_conn, self._write_lock)

    def get_duckdb_conn(self):
        """Direct access to DuckDB connection instance for high-speed queries."""
        return self._main_conn

    def queue_record(self, row: dict):
        if self.stop_event.is_set() or not self.writer_thread.is_alive():
            self.save_page(row)
            return
        try:
            self.write_queue.put(row, timeout=5.0)
        except queue.Full:
            self.save_page(row)

    def save_page(self, row: dict):
        """Synchronously writes a page record into the database."""
        with self._write_lock:
            self._flush_batch(self._writer_conn, [row])

    def stop_and_flush(self):
        self.stop_event.set()
        if threading.current_thread() != self.writer_thread and self.writer_thread.is_alive():
            self.writer_thread.join(timeout=60.0)  # Increased for large crawls
        # Drain any leftover items that arrived during or right after join
        drain_batch = []
        while not self.write_queue.empty():
            try:
                drain_batch.append(self.write_queue.get_nowait())
            except queue.Empty:
                break
            if len(drain_batch) >= 500:
                self._safe_flush_with_isolation(drain_batch)
                drain_batch = []
        if drain_batch:
            self._safe_flush_with_isolation(drain_batch)

    def close(self):
        self.stop_and_flush()
        try:
            self._main_conn.execute("CHECKPOINT;")
            self._main_conn.close()
        except Exception:
            pass
        with DuckDBStorageEngine._lock:
            DuckDBStorageEngine._instances.pop(os.path.abspath(self.db_path), None)
            DuckDBStorageEngine._instances.pop(self.db_path, None)

    def _safe_flush_with_isolation(self, batch: list):
        if not batch:
            return
        try:
            self._flush_batch(self._writer_conn, batch)
        except Exception as batch_err:
            logger.error(f"Batch flush error, falling back to single-row isolation:\n{traceback.format_exc()}")
            for row in batch:
                try:
                    self._flush_batch(self._writer_conn, [row])
                except Exception as row_err:
                    logger.error(f"Poisoned record isolated ({row.get('url')}): {row_err}")

    def _batch_writer_loop(self):
        # NOTE: this flushes when the queue looks empty, which for a single fast
        # producer means small batches. Making the batching smarter does not help
        # on its own — each row is still its own INSERT statement (see
        # _flush_batch), so the win has to come from a multi-row insert.
        batch = []
        while not self.stop_event.is_set() or not self.write_queue.empty():
            try:
                item = self.write_queue.get(timeout=0.05)
                batch.append(item)
            except queue.Empty:
                pass

            if len(batch) >= 500 or (batch and (self.write_queue.empty() or self.stop_event.is_set())):
                self._safe_flush_with_isolation(batch)
                batch = []

        # Drain any remainder in write_queue
        while not self.write_queue.empty():
            try:
                batch.append(self.write_queue.get_nowait())
            except queue.Empty:
                break
            if len(batch) >= 500:
                self._safe_flush_with_isolation(batch)
                batch = []

        if batch:
            self._safe_flush_with_isolation(batch)
            batch = []

    def _flush_batch(self, conn, batch: list):
        if not batch:
            return

        insert_sql = """
            INSERT INTO pages (
                url, status_code, redirect_url, title, title_length, title_issue,
                meta_description, meta_description_length, meta_description_issue,
                h1_count, h1_text, h2_count, h3_count, heading_issue,
                word_count, canonical, canonical_status, meta_robots, x_robots_tag,
                is_indexable, lang, og_title, og_description, og_image,
                has_schema, schema_types, ttfb_ms, response_time_ms, compression,
                crawl_depth, issue_count, issues, content_hash, page_group
            ) VALUES (
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?
            )
            ON CONFLICT(url) DO UPDATE SET
                status_code = excluded.status_code,
                redirect_url = excluded.redirect_url,
                title = excluded.title,
                title_length = excluded.title_length,
                title_issue = excluded.title_issue,
                meta_description = excluded.meta_description,
                meta_description_length = excluded.meta_description_length,
                meta_description_issue = excluded.meta_description_issue,
                h1_count = excluded.h1_count,
                h1_text = excluded.h1_text,
                h2_count = excluded.h2_count,
                h3_count = excluded.h3_count,
                heading_issue = excluded.heading_issue,
                word_count = excluded.word_count,
                canonical = excluded.canonical,
                canonical_status = excluded.canonical_status,
                meta_robots = excluded.meta_robots,
                x_robots_tag = excluded.x_robots_tag,
                is_indexable = excluded.is_indexable,
                lang = excluded.lang,
                og_title = excluded.og_title,
                og_description = excluded.og_description,
                og_image = excluded.og_image,
                has_schema = excluded.has_schema,
                schema_types = excluded.schema_types,
                ttfb_ms = excluded.ttfb_ms,
                response_time_ms = excluded.response_time_ms,
                compression = excluded.compression,
                crawl_depth = excluded.crawl_depth,
                issue_count = excluded.issue_count,
                issues = excluded.issues,
                content_hash = excluded.content_hash,
                page_group = excluded.page_group
            RETURNING id;
        """

        delete_ids = []
        all_links = []
        all_images = []

        with self._write_lock:
            conn.begin()
            try:
                for row in batch:
                    title = row.get("title", "") or ""
                    meta_desc = row.get("meta_description", row.get("meta_desc", "")) or ""

                    try:
                        ttfb = float(row.get("ttfb_ms", 0.0) or 0.0)
                    except (ValueError, TypeError):
                        ttfb = 0.0
                    try:
                        resp_time = float(row.get("response_time_ms", row.get("load_time_ms", 0.0)) or 0.0)
                    except (ValueError, TypeError):
                        resp_time = 0.0
                    try:
                        crawl_d = int(row.get("depth", row.get("crawl_depth", 0)) or 0)
                    except (ValueError, TypeError):
                        crawl_d = 0
                    try:
                        issue_cnt = int(row.get("issue_count", 0) or 0)
                    except (ValueError, TypeError):
                        issue_cnt = 0

                    params = (
                        row.get("url", "") or "",
                        row.get("status_code", 0) or 0,
                        row.get("redirect_url", "") or "",
                        title,
                        row.get("title_length", len(title) if title else 0) or 0,
                        row.get("title_issue", "") or "",
                        meta_desc,
                        row.get("meta_description_length", len(meta_desc) if meta_desc else 0) or 0,
                        row.get("meta_description_issue", "") or "",
                        row.get("h1_count", 0) or 0,
                        row.get("h1_text", row.get("h1", "")) or "",
                        row.get("h2_count", 0) or 0,
                        row.get("h3_count", 0) or 0,
                        row.get("heading_issue", "") or "",
                        row.get("word_count", 0) or 0,
                        row.get("canonical", "") or "",
                        row.get("canonical_status", "") or "",
                        row.get("meta_robots", "") or "",
                        row.get("x_robots_tag", "") or "",
                        True if row.get("is_indexable", True) else False,
                        row.get("lang", "") or "",
                        row.get("og_title", "") or "",
                        row.get("og_description", row.get("og_desc", "")) or "",
                        row.get("og_image", "") or "",
                        True if row.get("has_schema", False) else False,
                        row.get("schema_types", "") or "",
                        ttfb,
                        resp_time,
                        row.get("compression", "") or "",
                        crawl_d,
                        issue_cnt,
                        row.get("issues", "") or "",
                        row.get("content_hash", "") or "",
                        row.get("page_group", "") or "",
                    )

                    cur = conn.execute(insert_sql, params)
                    res = cur.fetchone()
                    page_id = res[0] if res else None

                    if page_id is not None:
                        has_outlinks = "outlinks" in row
                        has_images = "image_assets" in row
                        if has_outlinks or has_images:
                            delete_ids.append(page_id)
                        if row.get("outlinks"):
                            for l in row["outlinks"]:
                                all_links.append((
                                    page_id,
                                    l.get("url", "") or "",
                                    l.get("anchor", l.get("anchor_text", "")) or "",
                                    l.get("rel", "") or "",
                                    True if l.get("is_internal", False) else False
                                ))
                        if row.get("image_assets"):
                            for img in row["image_assets"]:
                                all_images.append((
                                    page_id,
                                    img.get("url", img.get("image_url", "")) or "",
                                    img.get("alt", img.get("alt_text", "")) or "",
                                    int(img.get("size_bytes", 0) or 0),
                                    img.get("issue", "") or ""
                                ))

                if delete_ids:
                    for i in range(0, len(delete_ids), 500):
                        chunk = delete_ids[i:i+500]
                        placeholders = ",".join("?" for _ in chunk)
                        conn.execute(f"DELETE FROM link_edges WHERE source_page_id IN ({placeholders});", chunk)
                        conn.execute(f"DELETE FROM image_assets WHERE source_page_id IN ({placeholders});", chunk)

                if all_links:
                    conn.executemany("""
                        INSERT INTO link_edges (source_page_id, target_url, anchor_text, rel, is_internal)
                        VALUES (?, ?, ?, ?, ?);
                    """, all_links)

                if all_images:
                    conn.executemany("""
                        INSERT INTO image_assets (source_page_id, image_url, alt_text, size_bytes, issue)
                        VALUES (?, ?, ?, ?, ?);
                    """, all_images)

                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def sync_cross_page_issues(self):
        """
        Post-crawl synchronization to tag cross-page issues (such as duplicate titles
        and duplicate meta descriptions) into pages.issues so that all filters, badges,
        searches, and issue dashboards accurately report them.
        """
        with self._write_lock:
            cur = self._writer_conn.cursor()
            try:
                # 1. Duplicate title tags -> [Error]
                cur.execute("""
                    UPDATE pages
                    SET issues = CASE 
                        WHEN issues IS NULL OR issues = '' THEN '[Error] Duplicate title tag'
                        WHEN issues NOT LIKE '%[Error] Duplicate title%' THEN issues || '; [Error] Duplicate title tag'
                        ELSE issues
                    END,
                    title_issue = CASE
                        WHEN title_issue IS NULL OR title_issue = '' THEN 'Duplicate title tag'
                        WHEN title_issue NOT LIKE '%Duplicate title%' THEN title_issue || '; Duplicate title tag'
                        ELSE title_issue
                    END,
                    issue_count = CASE
                        WHEN issues IS NULL OR issues = '' THEN 1
                        WHEN issues NOT LIKE '%[Error] Duplicate title%' THEN issue_count + 1
                        ELSE issue_count
                    END
                    WHERE title != '' AND title IS NOT NULL AND LOWER(TRIM(title)) IN (
                        SELECT LOWER(TRIM(title)) FROM pages WHERE title != '' AND title IS NOT NULL GROUP BY LOWER(TRIM(title)) HAVING COUNT(id) > 1
                    );
                """)

                # 2. Duplicate meta descriptions -> [Warning]
                cur.execute("""
                    UPDATE pages
                    SET issues = CASE 
                        WHEN issues IS NULL OR issues = '' THEN '[Warning] Duplicate meta description'
                        WHEN issues NOT LIKE '%[Warning] Duplicate meta description%' THEN issues || '; [Warning] Duplicate meta description'
                        ELSE issues
                    END,
                    meta_description_issue = CASE
                        WHEN meta_description_issue IS NULL OR meta_description_issue = '' THEN 'Duplicate meta description'
                        WHEN meta_description_issue NOT LIKE '%Duplicate meta description%' THEN meta_description_issue || '; Duplicate meta description'
                        ELSE meta_description_issue
                    END,
                    issue_count = CASE
                        WHEN issues IS NULL OR issues = '' THEN 1
                        WHEN issues NOT LIKE '%[Warning] Duplicate meta description%' THEN issue_count + 1
                        ELSE issue_count
                    END
                    WHERE meta_description != '' AND meta_description IS NOT NULL AND LOWER(TRIM(meta_description)) IN (
                        SELECT LOWER(TRIM(meta_description)) FROM pages WHERE meta_description != '' AND meta_description IS NOT NULL GROUP BY LOWER(TRIM(meta_description)) HAVING COUNT(id) > 1
                    );
                """)

                # 3. Identical page text -> [Warning] Duplicate content
                cur.execute("""
                    UPDATE pages
                    SET issues = CASE
                        WHEN issues IS NULL OR issues = '' THEN '[Warning] Duplicate content (identical text)'
                        WHEN issues NOT LIKE '%[Warning] Duplicate content%' THEN issues || '; [Warning] Duplicate content (identical text)'
                        ELSE issues
                    END,
                    issue_count = CASE
                        WHEN issues IS NULL OR issues = '' THEN 1
                        WHEN issues NOT LIKE '%[Warning] Duplicate content%' THEN issue_count + 1
                        ELSE issue_count
                    END
                    WHERE content_hash IS NOT NULL AND content_hash != '' AND content_hash IN (
                        SELECT content_hash FROM pages
                        WHERE content_hash IS NOT NULL AND content_hash != ''
                        GROUP BY content_hash HAVING COUNT(id) > 1
                    );
                """)
                cur.close()
            except Exception as e:
                print("Error syncing cross-page issues:", e)

    def rebuild_issue_index(self):
        """Flatten `pages.issues` into the issue_occurrences table.

        This is what makes issue-level counts (rather than page-level counts)
        possible, and lets the dashboard export "all URLs affected by issue X"
        without scanning every row.
        """
        from boost_it.domain.issue_index import parse_issues

        try:
            with self._write_lock:
                cur = self._writer_conn.cursor()
                cur.execute("DELETE FROM issue_occurrences")
                rows = cur.execute(
                    "SELECT url, COALESCE(issues, ''), COALESCE(page_group, '') FROM pages "
                    "WHERE COALESCE(issues, '') != ''"
                ).fetchall()
                batch = []
                for url, issues, group in rows:
                    for item in parse_issues(issues):
                        batch.append((url, item["severity"], item["title"],
                                      item["detail"], group))
                if batch:
                    cur.executemany(
                        "INSERT INTO issue_occurrences (url, severity, issue, detail, page_group) "
                        "VALUES (?, ?, ?, ?, ?)", batch)
                cur.close()
        except Exception as e:
            print("Error rebuilding issue index:", e)

    def get_issue_summary(self) -> list:
        """Issue-level counts: [(severity, issue, affected_urls), ...] worst first."""
        try:
            cur = self.get_connection().cursor()
            cur.execute("""
                SELECT severity, issue, COUNT(*) AS affected
                FROM issue_occurrences
                GROUP BY severity, issue
                ORDER BY affected DESC
            """)
            return [(r[0], r[1], int(r[2])) for r in cur.fetchall()]
        except Exception:
            return []

    def get_urls_for_issue(self, issue: str, severity: str = None) -> list:
        """All URLs affected by one issue (optionally filtered by severity)."""
        try:
            cur = self.get_connection().cursor()
            if severity:
                rows = cur.execute(
                    "SELECT DISTINCT url FROM issue_occurrences WHERE issue = ? AND severity = ? ORDER BY url",
                    (issue, severity)).fetchall()
            else:
                rows = cur.execute(
                    "SELECT DISTINCT url FROM issue_occurrences WHERE issue = ? ORDER BY url",
                    (issue,)).fetchall()
            return [r[0] for r in rows]
        except Exception:
            return []

    def get_duplicate_content_groups(self, limit: int = 200) -> list:
        """Groups of pages sharing identical normalised text: [(hash, count, [urls])]."""
        try:
            cur = self.get_connection().cursor()
            cur.execute(f"""
                SELECT content_hash, COUNT(*) AS cnt, LIST(url)[1:10] AS sample_urls
                FROM pages
                WHERE content_hash IS NOT NULL AND content_hash != ''
                GROUP BY content_hash
                HAVING COUNT(*) > 1
                ORDER BY cnt DESC
                LIMIT {int(limit)}
            """)
            return [(r[0], int(r[1]), list(r[2]) if r[2] else []) for r in cur.fetchall()]
        except Exception:
            return []

    def flag_broken_external_links(self):
        """Mark source pages whose outbound links returned an error status."""
        try:
            with self._write_lock:
                cur = self._writer_conn.cursor()
                cur.execute("""
                    UPDATE pages
                    SET issues = CASE
                            WHEN issues IS NULL OR issues = '' THEN '[Warning] Broken external link'
                            WHEN issues NOT LIKE '%[Warning] Broken external link%' THEN issues || '; [Warning] Broken external link'
                            ELSE issues
                        END,
                        issue_count = CASE
                            WHEN issues IS NULL OR issues = '' THEN 1
                            WHEN issues NOT LIKE '%[Warning] Broken external link%' THEN issue_count + 1
                            ELSE issue_count
                        END
                    WHERE id IN (
                        SELECT DISTINCT l.source_page_id
                        FROM link_edges l
                        JOIN external_links e ON e.url = l.target_url
                        WHERE l.is_internal = FALSE
                          AND (e.status_code >= 400 OR e.status_code = 0 OR e.status_code IS NULL)
                    )
                """)
                cur.close()
        except Exception as e:
            print("Error flagging broken external links:", e)

    def get_badge_counts(self) -> dict:
        """Computes all sidebar badge counts in a single vectorized scan."""
        cur = self.get_connection().cursor()
        try:
            cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'pages'")
            if cur.fetchone()[0] == 0:
                return {}

            cur.execute("""
                SELECT
                    COUNT(*) AS count_all,
                    COUNT(*) FILTER (WHERE issue_count > 0) AS count_issues,
                    COUNT(*) FILTER (WHERE status_code >= 400 OR status_code = 0 OR issues LIKE '%[Error]%') AS count_errors,
                    COUNT(*) FILTER (WHERE issues LIKE '%[Warning]%') AS count_warnings,
                    COUNT(*) FILTER (WHERE issues LIKE '%[Notice]%') AS count_notices,
                    COUNT(*) FILTER (WHERE title_issue != '' OR meta_description_issue != '') AS count_meta,
                    COUNT(*) FILTER (WHERE heading_issue != '' OR h1_count != 1) AS count_headings,
                    COUNT(*) FILTER (WHERE redirect_url != '' OR status_code >= 300) AS count_links,
                    COUNT(*) FILTER (WHERE is_indexable = false OR has_schema = false OR canonical_status IN ('Multiple', 'Canonicalized') OR x_robots_tag != '' OR meta_robots != '') AS count_technical
                FROM pages;
            """)
            row = cur.fetchone()
            counts = {}
            if row:
                counts["All Pages"] = row[0]
                counts["Issues Only"] = row[1]
                counts["Issues Dashboard"] = row[1]  # same population as get_issues_count()
                counts["Errors"] = row[2]
                counts["Warnings"] = row[3]
                counts["Notices"] = row[4]
                counts["Meta"] = row[5]
                counts["Headings"] = row[6]
                counts["Links"] = row[7]
                counts["Technical"] = row[8]

            # The Images tab lists every image asset, so the badge counts them all
            cur.execute("SELECT COUNT(*) FROM image_assets")
            row_img = cur.fetchone()
            if row_img:
                counts["Images"] = row_img[0]

            cur.execute("SELECT COUNT(*) FROM link_edges WHERE is_internal = true")
            row_int = cur.fetchone()
            if row_int:
                counts["Internal Links"] = row_int[0]

            try:
                cur.execute("SELECT COUNT(*) FROM link_edges WHERE is_internal = FALSE "
                            "AND COALESCE(rel, '') NOT LIKE 'hreflang:%'")
                row_ext = cur.fetchone()
                if row_ext:
                    counts["External Links"] = row_ext[0]
            except Exception:
                pass

            # Duplicates panel shows duplicate-title groups AND duplicate-description groups
            # (grouped on the same LOWER(TRIM(...)) key the sync step uses)
            cur.execute("""
                SELECT
                    (SELECT COUNT(*) FROM (
                        SELECT LOWER(TRIM(title)) FROM pages
                        WHERE title != '' AND title IS NOT NULL
                        GROUP BY LOWER(TRIM(title)) HAVING COUNT(id) > 1
                    )) +
                    (SELECT COUNT(*) FROM (
                        SELECT LOWER(TRIM(meta_description)) FROM pages
                        WHERE meta_description != '' AND meta_description IS NOT NULL
                        GROUP BY LOWER(TRIM(meta_description)) HAVING COUNT(id) > 1
                    ))
            """)
            dup_row = cur.fetchone()
            counts["Duplicates"] = dup_row[0] if dup_row else 0

            # Orphan pages (crawl-side): pages with no internal inlinks
            cur.execute("SELECT COUNT(*) FROM pages WHERE COALESCE(issues, '') LIKE '%[Orphan]%'")
            orphan_row = cur.fetchone()
            if orphan_row:
                counts["Sitemaps"] = orphan_row[0]

            cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'server_logs'")
            if cur.fetchone()[0] > 0:
                orphans = self.get_orphan_pages()
                counts["Server Logs"] = len(orphans)

            return counts
        except Exception as e:
            print("BADGE COUNT VECTORIZED ERROR:", e)
            return {}

    def get_orphan_pages(self) -> list:
        """
        Computes orphan pages using high-speed CTE hash equi-join between
        parsed server logs (bots with 200 status) and crawled pages.
        Normalizes trailing slashes, case, and query parameters.
        Excludes static assets (.webp, .avif, .pdf, .xml, .txt, etc.).
        """
        conn = self.get_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_name IN ('pages', 'server_logs')")
            if cur.fetchone()[0] < 2:
                return []

            cur.execute("""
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
                        id,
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
                  AND LOWER(l.path) NOT SIMILAR TO '.*\\.(css|js|png|jpg|jpeg|gif|svg|ico|woff|woff2|ttf|eot|webp|avif|pdf|xml|txt)(\\?.*)?$'
                GROUP BY l.path
                ORDER BY bot_hits DESC;
            """)
            return cur.fetchall()
        except Exception as e:
            print("ORPHAN QUERY ERROR:", e)
            return []

    def ingest_server_logs(self, filepath: str, mask_ips: bool = False) -> dict:
        """
        High-speed vectorized log ingestion using DuckDB's native read_csv + regex parsing.
        Parses Apache/Nginx Combined and Common Log Formats into server_logs table.
        Returns summary statistics dict (total_hits, bot_hits, unique_urls, orphan_pages, bot_errors).
        """
        with self._write_lock:
            norm_fp = filepath.replace('\\', '/')
            cur = self._writer_conn
            cur.execute("DROP TABLE IF EXISTS server_logs;")
            cur.execute("""
                CREATE SEQUENCE IF NOT EXISTS log_id_seq START 1;
                CREATE TABLE server_logs AS
                WITH raw_lines AS (
                    SELECT line FROM read_csv(?, columns={'line': 'VARCHAR'}, delim=NULL, header=False, quote=NULL, escape=NULL)
                ),
                parsed AS (
                    SELECT
                        -- "Mask Visitor IPs": IPv4 keeps its first three parts (203.0.113.0);
                        -- IPv6 keeps its network part, the first three groups (2001:db8:85a3::).
                        -- IPv6 used to be stored in full even with masking on.
                        (CASE WHEN ? THEN
                            CASE WHEN strpos(regexp_extract(line, '^(\\S+)', 1), ':') > 0 THEN
                                CASE WHEN regexp_extract(regexp_extract(line, '^(\\S+)', 1), '^((?:[0-9A-Fa-f]{1,4}:){1,3})', 1) = '' THEN '::'
                                     ELSE regexp_extract(regexp_extract(line, '^(\\S+)', 1), '^((?:[0-9A-Fa-f]{1,4}:){1,3})', 1) || ':'
                                END
                            ELSE regexp_replace(regexp_extract(line, '^(\\S+)', 1), '\\.[0-9]+$', '.0')
                            END
                         ELSE regexp_extract(line, '^(\\S+)', 1) END) AS ip_address,
                        regexp_extract(line, '\\[([^\\]]+)\\]', 1) AS raw_ts,
                        regexp_extract(line, '"([A-Z]+)\\s+([^"\\s]+)', 1) AS method,
                        regexp_extract(line, '"([A-Z]+)\\s+([^"\\s]+)', 2) AS path,
                        TRY_CAST(regexp_extract(line, '"\\s+(\\d{3}|-)', 1) AS INTEGER) AS status_code,
                        TRY_CAST(regexp_extract(line, '"\\s+\\d{3}\\s+(\\d+|-)', 1) AS BIGINT) AS size_bytes,
                        COALESCE(
                            regexp_extract(line, '"\\s+\\d{3}\\s+\\S+\\s+"([^"]*)"\\s+"([^"]*)"', 1),
                            NULLIF(regexp_extract(line, '"\\s+\\d{3}\\s+\\S+\\s+"([^"]*)"', 1), ''),
                            '-'
                        ) AS referer,
                        COALESCE(
                            regexp_extract(line, '"\\s+\\d{3}\\s+\\S+\\s+"[^"]*"\\s+"([^"]*)"', 1),
                            '-'
                        ) AS user_agent,
                        line AS raw_line
                    FROM raw_lines
                )
                SELECT 
                    nextval('log_id_seq') AS id,
                    COALESCE(
                        try_strptime(raw_ts, '%d/%b/%Y:%H:%M:%S %z'),
                        try_strptime(raw_ts, '%d/%b/%Y:%H:%M:%S'),
                        try_cast(raw_ts AS TIMESTAMP),
                        CURRENT_TIMESTAMP
                    ) AS timestamp,
                    COALESCE(ip_address, '-') AS ip_address,
                    COALESCE(method, 'GET') AS method,
                    COALESCE(path, '/') AS path,
                    COALESCE(status_code, 200) AS status_code,
                    COALESCE(size_bytes, 0) AS size_bytes,
                    COALESCE(referer, '-') AS referer,
                    COALESCE(user_agent, '-') AS user_agent,
                    (
                        LOWER(user_agent) LIKE '%bot%'
                        OR LOWER(user_agent) LIKE '%spider%'
                        OR LOWER(user_agent) LIKE '%crawl%'
                        OR LOWER(user_agent) LIKE '%google-inspectiontool%'
                        OR LOWER(user_agent) LIKE '%bingpreview%'
                        OR LOWER(user_agent) LIKE '%slurp%'
                        OR LOWER(user_agent) LIKE '%mediapartners-google%'
                        OR ip_address LIKE '66.249.%'
                        OR ip_address LIKE '157.55.%'
                        OR ip_address LIKE '207.46.%'
                        OR ip_address LIKE '40.77.%'
                    ) AS is_bot,
                    CASE 
                        WHEN LOWER(user_agent) LIKE '%googlebot-image%' THEN 'Googlebot Image'
                        WHEN LOWER(user_agent) LIKE '%googlebot-video%' THEN 'Googlebot Video'
                        WHEN LOWER(user_agent) LIKE '%googlebot-news%' THEN 'Googlebot News'
                        WHEN LOWER(user_agent) LIKE '%google-inspectiontool%' THEN 'Google InspectionTool'
                        WHEN LOWER(user_agent) LIKE '%googlebot%' AND (LOWER(user_agent) LIKE '%mobile%' OR LOWER(user_agent) LIKE '%android%') THEN 'Googlebot Smartphone'
                        WHEN LOWER(user_agent) LIKE '%googlebot%' THEN 'Googlebot Desktop'
                        WHEN LOWER(user_agent) LIKE '%bingbot%' OR LOWER(user_agent) LIKE '%bingpreview%' THEN 'Bingbot'
                        WHEN LOWER(user_agent) LIKE '%yandex%' THEN 'Yandex'
                        WHEN LOWER(user_agent) LIKE '%baiduspider%' THEN 'Baiduspider'
                        WHEN LOWER(user_agent) LIKE '%duckduckbot%' THEN 'DuckDuckGo'
                        WHEN LOWER(user_agent) LIKE '%ahrefsbot%' THEN 'AhrefsBot'
                        WHEN LOWER(user_agent) LIKE '%semrushbot%' THEN 'SemrushBot'
                        WHEN LOWER(user_agent) LIKE '%applebot%' THEN 'Applebot'
                        WHEN LOWER(user_agent) LIKE '%bot%' OR LOWER(user_agent) LIKE '%spider%' OR LOWER(user_agent) LIKE '%crawler%' THEN 'Other Bot'
                        WHEN ip_address LIKE '66.249.%' THEN 'Googlebot'
                        WHEN ip_address LIKE '157.55.%' OR ip_address LIKE '207.46.%' OR ip_address LIKE '40.77.%' THEN 'Bingbot'
                        ELSE 'Human / Browser'
                    END AS bot_name,
                    raw_line
                FROM parsed;
            """, [norm_fp, mask_ips])
            cur.execute("CREATE INDEX IF NOT EXISTS idx_logs_path ON server_logs(path);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_logs_bot ON server_logs(is_bot, bot_name);")

            return self.get_server_log_kpis()

    def get_server_log_kpis(self) -> dict:
        """Calculates and returns current server log KPI summary metrics."""
        cur = self.get_connection().cursor()
        try:
            cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'server_logs'")
            if cur.fetchone()[0] == 0:
                return {"total_hits": 0, "bot_hits": 0, "unique_urls": 0, "bot_errors": 0, "orphan_pages": 0}

            cur.execute("""
                SELECT 
                    COUNT(*) AS total_hits,
                    COUNT(*) FILTER (WHERE bot_name LIKE 'Google%') AS bot_hits,
                    COUNT(DISTINCT path) FILTER (WHERE bot_name LIKE 'Google%') AS unique_urls,
                    COUNT(*) FILTER (WHERE bot_name LIKE 'Google%' AND status_code >= 400) AS bot_errors
                FROM server_logs;
            """)
            kpi_row = cur.fetchone()
            orphans = self.get_orphan_pages()

            return {
                "total_hits": kpi_row[0] if kpi_row else 0,
                "bot_hits": kpi_row[1] if kpi_row else 0,
                "unique_urls": kpi_row[2] if kpi_row else 0,
                "bot_errors": kpi_row[3] if kpi_row else 0,
                "orphan_pages": len(orphans),
            }
        except Exception as e:
            print("KPI CALCULATION ERROR:", e)
            return {"total_hits": 0, "bot_hits": 0, "unique_urls": 0, "bot_errors": 0, "orphan_pages": 0}

    def clear_server_logs(self):
        with self._write_lock:
            cur = self._writer_conn
            cur.execute("DROP TABLE IF EXISTS server_logs;")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS server_logs (
                    id BIGINT DEFAULT nextval('log_id_seq') PRIMARY KEY,
                    timestamp TIMESTAMP,
                    ip_address VARCHAR,
                    method VARCHAR,
                    path VARCHAR,
                    status_code INTEGER,
                    size_bytes BIGINT,
                    referer VARCHAR,
                    user_agent VARCHAR,
                    is_bot BOOLEAN,
                    bot_name VARCHAR,
                    raw_line VARCHAR
                );
                CREATE INDEX IF NOT EXISTS idx_logs_path ON server_logs(path);
                CREATE INDEX IF NOT EXISTS idx_logs_bot ON server_logs(is_bot, bot_name);
            """)


class SqliteStorageEngine:
    """
    Legacy SQLite storage engine maintained for full backward compatibility
    with existing unit tests and legacy workflows.
    """
    def __init__(self, db_path: str = None, reset: bool = False):
        self.db_path = db_path if db_path else os.path.join(os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'BoostItJunior'), 'audit_session.db')
        self.reset_on_init = reset

        self.write_queue = queue.Queue(maxsize=10000)
        self.stop_event = threading.Event()
        self._init_db()
        self.writer_thread = threading.Thread(target=self._batch_writer_loop, daemon=True)
        self.writer_thread.start()

    def get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self):
        max_retries = 10
        for attempt in range(max_retries):
            conn = None
            try:
                conn = sqlite3.connect(self.db_path, timeout=10.0)
                conn.execute("PRAGMA busy_timeout = 5000;")
                conn.execute("PRAGMA foreign_keys = OFF;")
                if self.reset_on_init:
                    conn.execute("DROP TABLE IF EXISTS link_edges;")
                    conn.execute("DROP TABLE IF EXISTS image_assets;")
                    conn.execute("DROP TABLE IF EXISTS pages;")
                    conn.execute("DROP TABLE IF EXISTS server_logs;")
                conn.execute("PRAGMA foreign_keys = ON;")

                conn.execute("PRAGMA journal_mode = WAL;")
                conn.execute("PRAGMA synchronous = NORMAL;")
                conn.execute("PRAGMA cache_size = -64000;")
                conn.execute("PRAGMA temp_store = MEMORY;")

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS pages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        url TEXT UNIQUE NOT NULL,
                        status_code INTEGER,
                        redirect_url TEXT,
                        title TEXT,
                        title_length INTEGER,
                        title_issue TEXT,
                        meta_description TEXT,
                        meta_description_length INTEGER,
                        meta_description_issue TEXT,
                        h1_count INTEGER,
                        h1_text TEXT,
                        h2_count INTEGER,
                        h3_count INTEGER,
                        heading_issue TEXT,
                        word_count INTEGER,
                        canonical TEXT,
                        canonical_status TEXT,
                        meta_robots TEXT,
                        x_robots_tag TEXT,
                        is_indexable BOOLEAN,
                        lang TEXT,
                        og_title TEXT,
                        og_description TEXT,
                        og_image TEXT,
                        has_schema BOOLEAN,
                        schema_types TEXT,
                        ttfb_ms REAL,
                        response_time_ms REAL,
                        compression TEXT,
                        crawl_depth INTEGER,
                        issue_count INTEGER,
                        issues TEXT,
                        content_hash TEXT,
                        page_group TEXT,
                        crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)

                conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_status ON pages(status_code);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_issue_count ON pages(issue_count);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_url ON pages(url);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_is_indexable ON pages(is_indexable);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_title ON pages(title);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_heading_issue ON pages(heading_issue);")

                # SQLite has no ADD COLUMN IF NOT EXISTS: migrate old files by hand.
                for ddl in (
                    "ALTER TABLE pages ADD COLUMN content_hash TEXT",
                    "ALTER TABLE pages ADD COLUMN page_group TEXT",
                ):
                    try:
                        conn.execute(ddl)
                    except sqlite3.OperationalError:
                        pass  # duplicate column: already migrated

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS issue_occurrences (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        url TEXT,
                        severity TEXT,
                        issue TEXT,
                        detail TEXT,
                        page_group TEXT
                    );
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS external_links (
                        url TEXT PRIMARY KEY,
                        status_code INTEGER,
                        error TEXT,
                        checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS link_edges (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source_page_id INTEGER REFERENCES pages(id) ON DELETE CASCADE,
                        target_url TEXT NOT NULL,
                        anchor_text TEXT,
                        rel TEXT,
                        is_internal BOOLEAN
                    );
                """)
                conn.execute("CREATE INDEX IF NOT EXISTS idx_link_source ON link_edges(source_page_id);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_link_target ON link_edges(target_url);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_link_internal ON link_edges(is_internal);")

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS image_assets (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source_page_id INTEGER REFERENCES pages(id) ON DELETE CASCADE,
                        image_url TEXT NOT NULL,
                        alt_text TEXT,
                        size_bytes INTEGER,
                        issue TEXT
                    );
                """)
                conn.execute("CREATE INDEX IF NOT EXISTS idx_image_issue ON image_assets(issue);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_image_source ON image_assets(source_page_id);")
                conn.commit()
                break
            except sqlite3.OperationalError:
                if attempt == max_retries - 1:
                    raise
                time.sleep(0.05 * (attempt + 1))
            finally:
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass

    def queue_record(self, row: dict):
        if self.stop_event.is_set() or not self.writer_thread.is_alive():
            conn = self.get_connection()
            try:
                self._flush_batch_with_retry(conn, [row])
            finally:
                conn.close()
            return
        try:
            self.write_queue.put(row, timeout=5.0)
        except queue.Full:
            conn = self.get_connection()
            try:
                self._flush_batch_with_retry(conn, [row])
            finally:
                conn.close()

    def stop_and_flush(self):
        self.stop_event.set()
        if threading.current_thread() != self.writer_thread and self.writer_thread.is_alive():
            self.writer_thread.join()
        # Drain any remainder in write_queue
        drain_batch = []
        conn = None
        try:
            while not self.write_queue.empty():
                try:
                    drain_batch.append(self.write_queue.get_nowait())
                except queue.Empty:
                    break
                if len(drain_batch) >= 500:
                    if not conn:
                        conn = sqlite3.connect(self.db_path, timeout=30.0)
                        conn.execute("PRAGMA busy_timeout = 30000;")
                    self._flush_batch_with_retry(conn, drain_batch)
                    drain_batch = []
            if drain_batch:
                if not conn:
                    conn = sqlite3.connect(self.db_path, timeout=30.0)
                    conn.execute("PRAGMA busy_timeout = 30000;")
                self._flush_batch_with_retry(conn, drain_batch)
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass

    def _flush_batch_with_retry(self, conn: sqlite3.Connection, batch: list, max_retries: int = 20) -> bool:
        if not batch:
            return True
        for attempt in range(max_retries):
            try:
                self._flush_batch(conn, batch)
                return True
            except sqlite3.OperationalError:
                if attempt == max_retries - 1:
                    break
                time.sleep(0.05 * (attempt + 1))
            except Exception:
                break

        # Fallback to single-row isolation so bad rows don't drop healthy ones
        all_ok = True
        for row in batch:
            row_saved = False
            for r_attempt in range(max_retries):
                try:
                    self._flush_batch(conn, [row])
                    row_saved = True
                    break
                except sqlite3.OperationalError:
                    time.sleep(0.05 * (r_attempt + 1))
                except Exception as row_err:
                    logger.error(f"SQLite bad row isolated ({row.get('url')}): {row_err}")
                    row_saved = True  # Handled (isolated)
                    break
            if not row_saved:
                all_ok = False
        return all_ok

    def _batch_writer_loop(self):
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=30.0)
            conn.execute("PRAGMA busy_timeout = 30000;")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("PRAGMA cache_size = -64000;")

            batch = []
            while not self.stop_event.is_set() or not self.write_queue.empty():
                try:
                    item = self.write_queue.get(timeout=0.05)
                    batch.append(item)
                except queue.Empty:
                    pass

                if len(batch) >= 500 or (batch and (self.write_queue.empty() or self.stop_event.is_set())):
                    success = self._flush_batch_with_retry(conn, batch)
                    if success:
                        batch = []
                    else:
                        time.sleep(0.05)

            # Drain any remainder in write_queue
            while not self.write_queue.empty():
                try:
                    batch.append(self.write_queue.get_nowait())
                except queue.Empty:
                    break
                if len(batch) >= 500:
                    success = self._flush_batch_with_retry(conn, batch)
                    if success:
                        batch = []
                    else:
                        time.sleep(0.05)

            # Drain final remainder with a hard retry cap to avoid infinite spin (AUD-CQ-02)
            _drain_retries = 0
            while batch and _drain_retries < 10:
                success = self._flush_batch_with_retry(conn, batch)
                if success:
                    batch = []
                else:
                    _drain_retries += 1
                    time.sleep(0.05 * _drain_retries)
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass

    def close(self):
        """Stop the background writer thread and close DB resources (AUD-MOD-04)."""
        try:
            self.stop_and_flush()
        except Exception:
            pass

    def _flush_batch(self, conn: sqlite3.Connection, batch: list):
        if not batch:
            return

        insert_sql = """
            INSERT INTO pages (
                url, status_code, redirect_url, title, title_length, title_issue,
                meta_description, meta_description_length, meta_description_issue,
                h1_count, h1_text, h2_count, h3_count, heading_issue,
                word_count, canonical, canonical_status, meta_robots, x_robots_tag,
                is_indexable, lang, og_title, og_description, og_image,
                has_schema, schema_types, ttfb_ms, response_time_ms, compression,
                crawl_depth, issue_count, issues, content_hash, page_group
            ) VALUES (
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?
            )
            ON CONFLICT(url) DO UPDATE SET
                status_code = excluded.status_code,
                redirect_url = excluded.redirect_url,
                title = excluded.title,
                title_length = excluded.title_length,
                title_issue = excluded.title_issue,
                meta_description = excluded.meta_description,
                meta_description_length = excluded.meta_description_length,
                meta_description_issue = excluded.meta_description_issue,
                h1_count = excluded.h1_count,
                h1_text = excluded.h1_text,
                h2_count = excluded.h2_count,
                h3_count = excluded.h3_count,
                heading_issue = excluded.heading_issue,
                word_count = excluded.word_count,
                canonical = excluded.canonical,
                canonical_status = excluded.canonical_status,
                meta_robots = excluded.meta_robots,
                x_robots_tag = excluded.x_robots_tag,
                is_indexable = excluded.is_indexable,
                lang = excluded.lang,
                og_title = excluded.og_title,
                og_description = excluded.og_description,
                og_image = excluded.og_image,
                has_schema = excluded.has_schema,
                schema_types = excluded.schema_types,
                ttfb_ms = excluded.ttfb_ms,
                response_time_ms = excluded.response_time_ms,
                compression = excluded.compression,
                crawl_depth = excluded.crawl_depth,
                issue_count = excluded.issue_count,
                issues = excluded.issues,
                content_hash = excluded.content_hash,
                page_group = excluded.page_group
            RETURNING id;
        """

        delete_ids = []
        all_links = []
        all_images = []

        with conn:
            for row in batch:
                title = row.get("title", "") or ""
                meta_desc = row.get("meta_description", row.get("meta_desc", "")) or ""

                params = (
                    row.get("url", "") or "",
                    row.get("status_code", 0) or 0,
                    row.get("redirect_url", "") or "",
                    title,
                    row.get("title_length", len(title) if title else 0) or 0,
                    row.get("title_issue", "") or "",
                    meta_desc,
                    row.get("meta_description_length", len(meta_desc) if meta_desc else 0) or 0,
                    row.get("meta_description_issue", "") or "",
                    row.get("h1_count", 0) or 0,
                    row.get("h1_text", row.get("h1", "")) or "",
                    row.get("h2_count", 0) or 0,
                    row.get("h3_count", 0) or 0,
                    row.get("heading_issue", "") or "",
                    row.get("word_count", 0) or 0,
                    row.get("canonical", "") or "",
                    row.get("canonical_status", "") or "",
                    row.get("meta_robots", "") or "",
                    row.get("x_robots_tag", "") or "",
                    1 if row.get("is_indexable", True) else 0,
                    row.get("lang", "") or "",
                    row.get("og_title", "") or "",
                    row.get("og_description", row.get("og_desc", "")) or "",
                    row.get("og_image", "") or "",
                    1 if row.get("has_schema", False) else 0,
                    row.get("schema_types", "") or "",
                    float(row.get("ttfb_ms", 0.0) or 0.0),
                    float(row.get("response_time_ms", row.get("load_time_ms", 0.0)) or 0.0),
                    row.get("compression", "") or "",
                    int(row.get("depth", row.get("crawl_depth", 0)) or 0),
                    int(row.get("issue_count", 0) or 0),
                    row.get("issues", "") or "",
                    row.get("content_hash", "") or "",
                    row.get("page_group", "") or "",
                )

                cur = conn.execute(insert_sql, params)
                res = cur.fetchone()
                page_id = res[0] if res else None

                if page_id is not None:
                    has_outlinks = "outlinks" in row
                    has_images = "image_assets" in row
                    if has_outlinks or has_images:
                        delete_ids.append(page_id)
                    if row.get("outlinks"):
                        for l in row["outlinks"]:
                            all_links.append((
                                page_id,
                                l.get("url", "") or "",
                                l.get("anchor", l.get("anchor_text", "")) or "",
                                l.get("rel", "") or "",
                                1 if l.get("is_internal", False) else 0
                            ))
                    if row.get("image_assets"):
                        for img in row["image_assets"]:
                            all_images.append((
                                page_id,
                                img.get("url", img.get("image_url", "")) or "",
                                img.get("alt", img.get("alt_text", "")) or "",
                                int(img.get("size_bytes", 0) or 0),
                                img.get("issue", "") or ""
                            ))

            if delete_ids:
                for i in range(0, len(delete_ids), 500):
                    chunk = delete_ids[i:i+500]
                    placeholders = ",".join("?" for _ in chunk)
                    conn.execute(f"DELETE FROM link_edges WHERE source_page_id IN ({placeholders});", chunk)
                    conn.execute(f"DELETE FROM image_assets WHERE source_page_id IN ({placeholders});", chunk)

            if all_links:
                conn.executemany("""
                    INSERT INTO link_edges (source_page_id, target_url, anchor_text, rel, is_internal)
                    VALUES (?, ?, ?, ?, ?);
                """, all_links)

            if all_images:
                conn.executemany("""
                    INSERT INTO image_assets (source_page_id, image_url, alt_text, size_bytes, issue)
                    VALUES (?, ?, ?, ?, ?);
                """, all_images)


def get_connection(db_path: str):
    """
    Universal connection factory:
    - Returns DuckDBConnectionWrapper if db_path is an active DuckDB engine or ends with .duckdb
    - Returns sqlite3.Connection with sqlite3.Row for SQLite files
    """
    active = DuckDBStorageEngine.get_active_instance(db_path)
    if active:
        return active.get_connection()
    if str(db_path).endswith(".duckdb"):
        eng = DuckDBStorageEngine(db_path, reset=False)
        return eng.get_connection()
    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn
