from collections import defaultdict
import re

from boost_it.domain.issue_index import parse_issues

# Severity tag mapping
_SEV_MAP = {
    "Error":   "Error",
    "Warning": "Warning",
    "Notice":  "Notice",
}

# Category classification by keyword
_CAT_MAP = {
    "Meta":          ["title", "description", "meta", "og:", "canonical", "hreflang"],
    "Content":       ["word", "content", "h1", "h2", "heading", "duplicate", "thin", "soft 404"],
    "Assets":        ["image", "alt", "src", "img", "javascript", "css", "script", "width/height"],
    "Crawlability":  ["robot", "noindex", "redirect", "broken", "404", "500", "blocked", "sitemap",
                      "orphan", "internal link", "viewport", "insecure", "conflicting signals",
                      # "HTTP 503", "HTTP 0 (connection failed)", "WAF / Bot Challenge ..."
                      "http ", "waf"],
}

# Ordered (regex on the cleaned issue title, how-to-fix guide key) pairs.
_GUIDE_RULES = [
    (r"^duplicate title", "duplicate_title"),
    (r"^duplicate meta description", "duplicate_desc"),
    (r"^multiple title", "multiple_titles"),
    (r"^missing title", "missing_title"),
    (r"^title too short", "title_short"),
    (r"^title too long", "title_long"),
    (r"^missing meta description", "missing_desc"),
    (r"^meta description too short", "desc_short"),
    (r"^meta description too long", "desc_long"),
    (r"^multiple h1", "multiple_h1"),
    (r"^(no h1|empty h1)", "missing_h1"),
    (r"missing alt", "missing_alt"),
    (r"^low word count", "thin_content"),
    (r"noindex", "noindex"),
    (r"^http 5\d\d", "5xx"),
    (r"^http (4\d\d|0\b)", "4xx"),
    (r"^(temporary )?redirect", "redirect"),
    (r"canonical", "canonical"),
    (r"ttfb|time to first byte", "slow_ttfb"),
    (r"^orphan|^no internal links|orphan", "orphan"),
    (r"soft 404", "soft_404"),
    (r"invalid hreflang", "hreflang"),
    (r"^missing viewport", "viewport"),
    (r"insecure http", "mixed_content"),
    (r"heading levels skipped", "heading_order"),
    (r"width/height", "image_dimensions"),
    (r"^broken external link", "broken_external"),
    (r"^duplicate content", "duplicate_content"),
    (r"^schema |json-ld", "structured_data"),
    (r"^waf", "waf_block"),
    (r"^title and (h1|meta description) are identical", "identical_tags"),
    (r"^non-html resource", "non_html"),
]

_DUP_TITLE_LABEL = "Duplicate title tag"
_DUP_DESC_LABEL = "Duplicate meta description"


def _classify_cat(title: str) -> str:
    t = title.lower()
    for cat, keywords in _CAT_MAP.items():
        if any(k in t for k in keywords):
            return cat
    return "Other"


def _guide_key_for(title: str) -> str:
    t = title.strip().lower()
    for pattern, key in _GUIDE_RULES:
        if re.search(pattern, t):
            return key
    return "default"


def _normalize_issue_title(title: str) -> str:
    """Collapse per-URL / per-count detail so equal issues land in one group."""
    t = title
    t = re.sub(r"^\d+\s+image\(s\) missing alt text$", "Images missing alt text", t, flags=re.I)
    t = re.sub(r"^\d+\s+image\(s\) missing width/height.*$", "Images missing width/height", t, flags=re.I)
    t = re.sub(r"^\d+\s+insecure http:// subresource.*$", "Insecure http:// subresources", t, flags=re.I)
    t = re.sub(r"^Redirect chain.*$", "Redirect chain", t, flags=re.I)
    t = re.sub(r"^Redirect\s*->.*$", "Redirect", t, flags=re.I)
    t = re.sub(r"^Canonicalized to .*$", "Canonicalized to a different URL", t, flags=re.I)
    t = re.sub(r"^Invalid hreflang code .*$", "Invalid hreflang code", t, flags=re.I)
    t = re.sub(r"^HTTP 0\b.*$", "HTTP 0 (connection failed)", t, flags=re.I)
    return t


class DashboardController:
    def __init__(self, db_engine):
        self.db_engine = db_engine

    def fetch_issues_summary(self):
        """Return issues grouped by severity for the Issues Dashboard.

        Returns a dict:
        {
            "Error":   [{"title": str, "count": int, "sample_url": str, "cat": str,
                         "sev": str, "guide_key": str}, ...],
            "Warning": [...],
            "Notice":  [...],
        }
        """
        if not self.db_engine:
            return None

        grouped = {"Error": {}, "Warning": {}, "Notice": {}}

        try:
            conn = self.db_engine.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT url, issues FROM pages WHERE issues != '' AND issues IS NOT NULL")
            for url, issues_str in cur.fetchall():
                if not issues_str:
                    continue
                # An issue may be counted only once per page
                seen_on_page = set()
                for item in parse_issues(issues_str):
                    sev = item["severity"]
                    clean_title = item["title"]
                    if not clean_title:
                        continue
                    key = (sev, clean_title)
                    if key in seen_on_page:
                        continue
                    seen_on_page.add(key)
                    bucket = grouped.get(sev, grouped["Notice"])
                    if clean_title not in bucket:
                        bucket[clean_title] = {
                            "title":      clean_title,
                            "count":      0,
                            "sample_url": "",
                            "cat":        _classify_cat(clean_title),
                            "sev":        sev,
                            "guide_key":  _guide_key_for(clean_title),
                        }
                    bucket[clean_title]["count"] += 1
                    if not bucket[clean_title]["sample_url"]:
                        bucket[clean_title]["sample_url"] = url

            # Duplicates are normally tagged into pages.issues once the crawl has been
            # finalised (sync_cross_page_issues). Until then, derive them live so the
            # dashboard never under-reports them.
            self._add_live_duplicates(cur, grouped, "title", _DUP_TITLE_LABEL, "Error", "duplicate_title")
            self._add_live_duplicates(cur, grouped, "meta_description", _DUP_DESC_LABEL, "Warning", "duplicate_desc")

            # Convert inner dicts to sorted lists (highest count first)
            return {
                sev: sorted(items.values(), key=lambda x: x["count"], reverse=True)
                for sev, items in grouped.items()
            }
        except Exception as e:
            print("DashboardController: Failed to fetch issues summary:", e)
            return None

    @staticmethod
    def _add_live_duplicates(cur, grouped, column, label, sev, guide_key):
        bucket = grouped[sev]
        if label in bucket:
            return  # already tagged by sync_cross_page_issues
        try:
            cur.execute(f"""
                SELECT COUNT(*), MIN(url) FROM pages
                WHERE {column} != '' AND {column} IS NOT NULL AND {column} IN (
                    SELECT {column} FROM pages
                    WHERE {column} != '' AND {column} IS NOT NULL
                    GROUP BY {column} HAVING COUNT(id) > 1
                )
            """)
            row = cur.fetchone()
        except Exception:
            return
        if row and row[0]:
            bucket[label] = {
                "title":      label,
                "count":      int(row[0]),
                "sample_url": row[1] or "",
                "cat":        _classify_cat(label),
                "sev":        sev,
                "guide_key":  guide_key,
            }
