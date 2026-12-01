import re
import sqlite3

class PageRepository:


    def validate_canonicals(self):
        """
        Validates that canonical URLs point to 200 OK pages and detects loops.
        """
        try:
            conn = self.db.get_connection()
            # Broken canonical
            conn.execute("""
                UPDATE pages 
                SET issues = issues || '; [Error] Broken Canonical (4xx/5xx)',
                    issue_count = issue_count + 1
                WHERE canonical != '' 
                  AND issues NOT LIKE '%[Error] Broken Canonical%'
                  AND canonical IN (
                      SELECT url FROM pages WHERE status_code >= 400 OR status_code = 0
                  )
            """)
            # Redirected canonical
            conn.execute("""
                UPDATE pages 
                SET issues = issues || '; [Warning] Redirected Canonical',
                    issue_count = issue_count + 1
                WHERE canonical != '' 
                  AND issues NOT LIKE '%[Warning] Redirected Canonical%'
                  AND canonical IN (
                      SELECT url FROM pages WHERE status_code IN (301, 302, 307, 308)
                  )
            """)
            # Canonical loop (A -> B -> A)
            conn.execute("""
                UPDATE pages 
                SET issues = issues || '; [Error] Canonical Loop Detected',
                    issue_count = issue_count + 1
                WHERE canonical != '' 
                  AND issues NOT LIKE '%[Error] Canonical Loop Detected%'
                  AND url IN (
                      SELECT p1.url FROM pages p1
                      JOIN pages p2 ON p1.canonical = p2.url
                      WHERE p2.canonical = p1.url AND p1.url != p2.url
                  )
            """)
            # Canonical pointing at a noindex page: the canonical is a null signal
            conn.execute("""
                UPDATE pages
                SET issues = issues || '; [Warning] Canonical Target Is Noindex',
                    issue_count = issue_count + 1
                WHERE canonical != ''
                  AND issues NOT LIKE '%[Warning] Canonical Target Is Noindex%'
                  AND canonical IN (
                      SELECT url FROM pages
                      WHERE is_indexable = FALSE AND status_code BETWEEN 200 AND 299
                  )
            """)
            conn.commit()
        except Exception as e:
            print(f"Error validating canonicals: {e}")

    def validate_hreflangs(self):
        """
        Validates bidirectional hreflang reciprocity.
        If Page A links to Page B with hreflang, Page B must link to Page A with hreflang.
        """
        try:
            conn = self.db.get_connection()
            conn.execute("""
                UPDATE pages
                SET issues = issues || '; [Error] Missing Hreflang Return Link',
                    issue_count = issue_count + 1
                WHERE issues NOT LIKE '%[Error] Missing Hreflang Return Link%'
                  AND id IN (
                    SELECT DISTINCT pA.id
                    FROM pages pA
                    JOIN link_edges lA ON lA.source_page_id = pA.id
                    JOIN pages pB ON pB.url = lA.target_url
                    WHERE lA.rel LIKE 'hreflang:%'
                      AND NOT EXISTS (
                          SELECT 1 FROM link_edges lB
                          WHERE lB.source_page_id = pB.id
                            AND lB.target_url = pA.url
                            AND lB.rel LIKE 'hreflang:%'
                      )
                  )
            """)
            conn.commit()
        except Exception as e:
            print(f"Error validating hreflangs: {e}")

    def calculate_orphans(self):
        """
        Identifies orphan pages: successfully crawled pages with no internal
        link edges pointing at them.

        The start URL is the only page at crawl depth 0, so depth > 0 is now a
        reliable "discovered somewhere" test (sitemap URLs used to be queued at
        depth 0, which silently excluded every sitemap-only orphan).
        """
        try:
            conn = self.db.get_connection()
            conn.execute("""
                UPDATE pages 
                SET issues = issues || '; [Orphan] No internal links',
                    issue_count = issue_count + 1
                WHERE crawl_depth > 0 
                  AND status_code BETWEEN 200 AND 299
                  AND issues NOT LIKE '%[Orphan]%'
                  AND url NOT IN (
                      SELECT target_url FROM link_edges WHERE is_internal = True
                  )
            """)
            conn.commit()
        except Exception as e:
            print(f"Error calculating orphans: {e}")


    def __init__(self, db_engine):
        self.db = db_engine

    def get_page_by_url(self, url: str) -> dict:
        """Returns a single page row as a dict by its URL, or None if not found."""
        try:
            conn = self.db.get_connection()
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT * FROM pages WHERE url = ?", (url,))
            row = cur.fetchone()
            if row:
                return dict(row)
            return None
        except Exception as e:
            print("PageRepository.get_page_by_url ERROR:", e)
            return None

    def get_duplicate_titles_summary(self, limit: int = 500) -> list:
        """Returns a list of tuples (title, count, [sample_urls])."""
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute(f"""
                SELECT MIN(title) AS title, COUNT(id) AS cnt, LIST(url)[1:10] AS sample_urls
                FROM pages
                WHERE title != '' AND title IS NOT NULL
                GROUP BY LOWER(TRIM(title))
                HAVING COUNT(id) > 1
                ORDER BY cnt DESC
                LIMIT {limit}
            """)
            return [(r[0], list(r[2]) if r[2] else []) for r in cur.fetchall()]
        except Exception as e:
            print("PageRepository.get_duplicate_titles_summary ERROR:", e)
            return []

    def get_duplicate_descriptions_summary(self, limit: int = 500) -> list:
        """Returns a list of tuples (meta_description, count, [sample_urls])."""
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute(f"""
                SELECT MIN(meta_description) AS meta_description, COUNT(id) AS cnt, LIST(url)[1:10] AS sample_urls
                FROM pages
                WHERE meta_description != '' AND meta_description IS NOT NULL
                GROUP BY LOWER(TRIM(meta_description))
                HAVING COUNT(id) > 1
                ORDER BY cnt DESC
                LIMIT {limit}
            """)
            return [(r[0], list(r[2]) if r[2] else []) for r in cur.fetchall()]
        except Exception as e:
            print("PageRepository.get_duplicate_descriptions_summary ERROR:", e)
            return []

    def get_status_code_summary(self) -> dict:
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("""
                SELECT
                    COUNT(*) FILTER (WHERE status_code >= 200 AND status_code < 300) AS ok,
                    COUNT(*) FILTER (WHERE status_code >= 300 AND status_code < 400) AS redir,
                    COUNT(*) FILTER (WHERE status_code >= 400 OR status_code = 0) AS err
                FROM pages
            """)
            row = cur.fetchone()
            if row:
                return {"ok": row[0] or 0, "redir": row[1] or 0, "err": row[2] or 0}
            return {"ok": 0, "redir": 0, "err": 0}
        except Exception as e:
            print("PageRepository.get_status_code_summary ERROR:", e)
            return {"ok": 0, "redir": 0, "err": 0}

    _NO_ALT_RE = re.compile(r"\[Warning\] (\d+) image\(s\) missing alt text")

    def get_broken_and_no_alt_counts(self) -> dict:
        """The Broken and No Alt Text stat cards, computed from the stored crawl.

        During a live crawl these two cards are counted from per-page UI events.
        A loaded audit has no such events, so the cards stayed at 0 (or kept the
        previous crawl's numbers). Both are recomputed here with the same rules:
          broken: pages with a 4xx/5xx status or no response (status 0)
          no_alt: images without alt text, summed from each page's
                  "[Warning] N image(s) missing alt text" issue, which is the same
                  per-page count the live crawl adds up (it includes images with no
                  resolvable src, which image_assets does not store).
        """
        counts = {"broken": 0, "no_alt": 0}
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages WHERE status_code >= 400 OR status_code = 0")
            row = cur.fetchone()
            counts["broken"] = int(row[0] or 0) if row else 0
            cur.execute("SELECT issues FROM pages WHERE issues LIKE '%missing alt text%'")
            for (issues,) in cur.fetchall():
                m = self._NO_ALT_RE.search(issues or "")
                if m:
                    counts["no_alt"] += int(m.group(1))
        except Exception as e:
            print("PageRepository.get_broken_and_no_alt_counts ERROR:", e)
        return counts

    def site_was_unreachable(self) -> bool:
        """True when the crawl stored pages but not one of them got an HTTP response.

        status_code 0 means the request itself failed (DNS, refused connection,
        timeout, SSL error). If every page is 0 the site was never reached, and the
        audit should say so instead of reporting a normal "complete" result.
        """
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("""
                SELECT COUNT(*), COUNT(*) FILTER (WHERE status_code > 0) FROM pages
            """)
            row = cur.fetchone()
            return bool(row and (row[0] or 0) > 0 and (row[1] or 0) == 0)
        except Exception as e:
            print("PageRepository.site_was_unreachable ERROR:", e)
            return False

    def has_pages_table(self) -> bool:
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'pages'")
            return cur.fetchone()[0] > 0
        except Exception:
            return True

    def get_issues_count(self) -> int:
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM pages WHERE issue_count > 0")
            return cur.fetchone()[0]
        except Exception:
            return 0

    def get_duplicate_titles_count(self) -> int:
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT LOWER(TRIM(title)) FROM pages WHERE title != '' AND title IS NOT NULL GROUP BY 1 HAVING COUNT(id) > 1")
            return len(cur.fetchall())
        except Exception:
            return 0

    def get_duplicate_descriptions_count(self) -> int:
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT LOWER(TRIM(meta_description)) FROM pages WHERE meta_description != '' AND meta_description IS NOT NULL GROUP BY 1 HAVING COUNT(id) > 1")
            return len(cur.fetchall())
        except Exception:
            return 0

    def get_pages_by_issue(self, issue_pattern: str) -> list:
        try:
            conn = self.db.get_connection()
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT * FROM pages WHERE issues LIKE ?", (f"%{issue_pattern}%",))
            return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            print("PageRepository.get_pages_by_issue ERROR:", e)
            return []

    def get_pages_by_issue_title(self, clean_title: str) -> list:
        try:
            conn = self.db.get_connection()
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            
            term_l = clean_title.lower()
            query = "SELECT * FROM pages WHERE LOWER(issues) LIKE LOWER(?)"
            args = []

            if term_l.startswith("http 5") or "5xx" in term_l:
                args = ["%HTTP 5%"]
            elif term_l.startswith("http "):
                args = [f"%{clean_title}%"]
            elif "duplicate title" in term_l:
                query = "SELECT * FROM pages WHERE issues LIKE '%duplicate title%' OR title IN (SELECT title FROM pages WHERE title != '' AND title IS NOT NULL GROUP BY title HAVING COUNT(id) > 1)"
                args = []
            elif "duplicate meta" in term_l or "duplicate desc" in term_l:
                query = "SELECT * FROM pages WHERE issues LIKE '%duplicate meta%' OR meta_description IN (SELECT meta_description FROM pages WHERE meta_description != '' AND meta_description IS NOT NULL GROUP BY meta_description HAVING COUNT(id) > 1)"
                args = []
            elif "missing title" in term_l:
                args = ["%missing title%"]
            elif "missing meta" in term_l or "missing desc" in term_l:
                args = ["%missing meta%"]
            elif "no h1" in term_l or "missing h1" in term_l:
                args = ["%no h1%"]
            elif "missing alt" in term_l:
                args = ["%missing alt%"]
            elif term_l == "redirect":
                args = ["%redirect ->%"]
            elif term_l.startswith("canonicalized to"):
                args = ["%canonicalized to%"]
            else:
                args = [f"%{clean_title}%"]

            cur.execute(query + " ORDER BY url ASC", args)
            return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            print("PageRepository.get_pages_by_issue_title ERROR:", e)
            return []

    def get_tab_query(self, tab: str, q: str, f_col: str, sort_col: str, sort_rev: bool, tab_columns: list, ignore_search: bool = False) -> tuple:
        db_col_name = None
        if not ignore_search and f_col != "All Columns":
            for header, db_c, _, _ in tab_columns:
                if header == f_col:
                    db_col_name = db_c
                    break

        if tab == "All Pages":
            # One grouped scan instead of a correlated COUNT(*) per returned row.
            # hreflang annotations are stored as link edges for reciprocity
            # checks but are not real inlinks, so they are excluded here.
            base = ("WITH inl AS ("
                    "  SELECT target_url, COUNT(*) AS c FROM link_edges"
                    "  WHERE is_internal = TRUE AND COALESCE(rel, '') NOT LIKE 'hreflang:%'"
                    "  GROUP BY target_url"
                    ") SELECT p.*, COALESCE(inl.c, 0) AS inlinks"
                    " FROM pages p LEFT JOIN inl ON inl.target_url = p.url WHERE 1=1")
            col_map = {"url": "p.url", "title": "p.title", "inlinks": "inlinks",
                       "crawl_depth": "p.crawl_depth", "page_group": "p.page_group"}
            default_cols = ["p.url", "p.title"]
        elif tab == "Sitemaps":
            base = ("WITH inl AS ("
                    "  SELECT target_url, COUNT(*) AS c FROM link_edges"
                    "  WHERE is_internal = TRUE AND COALESCE(rel, '') NOT LIKE 'hreflang:%'"
                    "  GROUP BY target_url"
                    ") SELECT p.*, COALESCE(inl.c, 0) AS inlinks,"
                    " CASE WHEN COALESCE(inl.c, 0) = 0 THEN 'Orphan' ELSE 'Linked' END AS is_orphan"
                    " FROM pages p LEFT JOIN inl ON inl.target_url = p.url"
                    " WHERE p.issues LIKE '%[Orphan]%'")
            col_map = {"url": "p.url", "inlinks": "inlinks", "is_orphan": "is_orphan"}
            default_cols = ["p.url", "p.issues"]
        elif tab == "Internal Links":
            base = "SELECT p.url as source_url, l.target_url, l.anchor_text, l.rel FROM link_edges l JOIN pages p ON l.source_page_id = p.id WHERE l.is_internal = 1"
            col_map = {"source_url": "p.url", "target_url": "l.target_url", "anchor_text": "l.anchor_text", "rel": "l.rel"}
            default_cols = ["p.url", "l.target_url", "l.anchor_text"]
        elif tab == "External Links":
            # Outbound links were stored in link_edges and never shown anywhere.
            base = ("SELECT p.url as source_url, l.target_url, l.anchor_text, l.rel, "
                    "e.status_code, COALESCE(e.error, '') AS error "
                    "FROM link_edges l "
                    "JOIN pages p ON l.source_page_id = p.id "
                    "LEFT JOIN external_links e ON e.url = l.target_url "
                    "WHERE l.is_internal = FALSE AND COALESCE(l.rel, '') NOT LIKE 'hreflang:%'")
            col_map = {"source_url": "p.url", "target_url": "l.target_url",
                       "anchor_text": "l.anchor_text", "rel": "l.rel",
                       "status_code": "e.status_code"}
            default_cols = ["l.target_url", "p.url"]
        elif tab == "Images":
            base = "SELECT p.url as url, i.image_url, i.alt_text, i.size_bytes, i.issue FROM image_assets i JOIN pages p ON i.source_page_id = p.id WHERE 1=1"
            col_map = {"url": "p.url", "image_url": "i.image_url", "alt_text": "i.alt_text", "size_bytes": "i.size_bytes", "issue": "i.issue"}
            default_cols = ["p.url", "i.image_url", "i.alt_text"]
        elif tab == "Issues Only":
            base = "SELECT * FROM pages WHERE issue_count > 0"
            col_map = {}
            default_cols = ["url", "issues"]
        elif tab == "Errors":
            base = "SELECT * FROM pages WHERE (status_code >= 400 OR status_code == 0 OR issues LIKE '%[Error]%')"
            col_map = {}
            default_cols = ["url", "issues"]
        elif tab == "Warnings":
            base = "SELECT * FROM pages WHERE issues LIKE '%[Warning]%'"
            col_map = {}
            default_cols = ["url", "issues"]
        elif tab == "Notices":
            base = "SELECT * FROM pages WHERE issues LIKE '%[Notice]%'"
            col_map = {}
            default_cols = ["url", "issues"]
        elif tab == "Meta":
            # Open Graph tags are a social-sharing concern, not a Meta audit
            # finding; including them put every page of a site without OG tags
            # in this tab.
            base = "SELECT * FROM pages WHERE (title_issue != '' OR meta_description_issue != '')"
            col_map = {}
            default_cols = ["url", "title", "meta_description"]
        elif tab == "Headings":
            base = "SELECT * FROM pages WHERE (heading_issue != '' OR h1_count != 1)"
            col_map = {}
            default_cols = ["url", "h1_text"]
        elif tab == "Links":
            base = "SELECT * FROM pages WHERE (redirect_url != '' OR status_code >= 300)"
            col_map = {}
            default_cols = ["url", "redirect_url"]
        elif tab == "Technical":
            # A missing canonical is already a Warning on every page; listing it
            # here too made this tab 100% of the crawl.
            base = ("SELECT * FROM pages WHERE (is_indexable = 0 OR has_schema = 0"
                    " OR canonical_status IN ('Multiple', 'Canonicalized')"
                    " OR x_robots_tag != '' OR meta_robots != '')")
            col_map = {}
            default_cols = ["url", "canonical"]
        else: # All Pages
            base = "SELECT * FROM pages WHERE 1=1"
            col_map = {}
            default_cols = ["url", "title", "issues"]

        query = base
        args = []
        if q:
            if db_col_name:
                col_expr = col_map.get(db_col_name, db_col_name)
                # q arrives lower-cased from the UI, so compare case-insensitively
                query += f" AND LOWER(CAST({col_expr} AS VARCHAR)) LIKE ?"
                args.append(f"%{q}%")
            else:
                clauses = []
                for c in default_cols:
                    clauses.append(f"LOWER(CAST({c} AS VARCHAR)) LIKE ?")
                    args.append(f"%{q}%")
                query += " AND (" + " OR ".join(clauses) + ")"

        if ignore_search:
            return query, tuple(args)

        valid_cols = [c[1] for c in tab_columns]
        s_col = sort_col if sort_col in valid_cols else (valid_cols[0] if valid_cols else "url")
        # Sort by the qualified expression, not the bare column name: joined
        # tabs (External Links) have a status_code on both sides of the join and
        # "ORDER BY status_code" is ambiguous.
        s_expr = col_map.get(s_col, s_col)
        query += f" ORDER BY {s_expr} {'DESC' if sort_rev else 'ASC'}"
        return query, tuple(args)

    def fetch_pages_for_tab(self, tab: str, q: str, f_col: str, sort_col: str, sort_rev: bool, tab_columns: list, limit: int, offset: int) -> list:
        try:
            query, args = self.get_tab_query(tab, q, f_col, sort_col, sort_rev, tab_columns, ignore_search=False)
            query += f" LIMIT {limit} OFFSET {offset}"
            conn = self.db.get_connection()
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(query, args)
            return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            print("PageRepository.fetch_pages_for_tab ERROR:", e)
            return []

    def get_tab_count(self, tab: str, q: str = "", f_col: str = "All Columns", tab_columns: list = None, ignore_search: bool = True) -> int:
        try:
            query, args = self.get_tab_query(tab, q, f_col, "", False, tab_columns or [], ignore_search=ignore_search)
            query_no_order = query.split(" ORDER BY ")[0] if " ORDER BY " in query else query
            count_query = f"SELECT COUNT(*) FROM ({query_no_order})"
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute(count_query, args)
            return cur.fetchone()[0]
        except Exception as e:
            print("PageRepository.get_tab_count ERROR:", e)
            return 0
