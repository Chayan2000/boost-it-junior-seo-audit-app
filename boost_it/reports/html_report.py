"""html_report.py — the interactive, self-contained HTML audit report.

Laid out like a full site-audit report:

* **Overview** — site health, how the crawled pages split (healthy, have issues,
  redirect, broken, blocked), error / warning / notice totals, top issues and
  issues by category.
* **Issues** — every check grouped by severity. Each one opens to "About this
  issue", "How to fix" and the pages it affects, with a per-page detail such as
  the offending title, the redirect target or the broken link. Checks that
  found nothing are listed too, in green, so the reader sees what passed.
* **Crawled Pages** — every crawled URL with its status, issues, word count,
  inlinks, depth and response time.

Everything is rendered and escaped here in Python, so the file reads the same
with JavaScript turned off (PDF printing, mail previews, locked-down viewers).
The script at the end only adds tabs, filters, search, sorting, paging, copy and
CSV download. It reads text with textContent and never writes crawled text
back into the page as HTML: crawled URLs and titles come from the audited site
and must not be able to run script in the report.
"""

from __future__ import annotations

import html as _html
import re
from collections import defaultdict

from boost_it.controllers.dashboard_controller import _classify_cat, _guide_key_for
from boost_it.domain.how_to_fix_guides import HOW_TO_FIX_GUIDES
from boost_it.domain.issue_index import parse_issues

SEVERITIES = ("Error", "Warning", "Notice")
CATEGORIES = ("Crawlability", "Meta", "Content", "Assets", "Other")

# Page states, in the order the overview bar and legend show them.
PAGE_STATES = (
    ("healthy", "Healthy"),
    ("issues", "Have issues"),
    ("redirect", "Redirect"),
    ("blocked", "Blocked (noindex)"),
    ("broken", "Broken"),
)

# Rows per issue / pages in the table. The interactive report pages through
# them; the printable one (PDF) shows the first few, as a printed report would.
ISSUE_ROW_CAP = 1000
PAGE_ROW_CAP = 5000
PRINT_ISSUE_ROW_CAP = 50
PRINT_PAGE_ROW_CAP = 100

# Every check the crawl runs, so the report can list the ones that found
# nothing ("0 pages") as passed. A check counts as failed when any issue found
# on the site matches its pattern. Checks that only run in some crawls (broken
# external links needs external link checking) carry a `needs` key.
CHECKS = (
    ("Error", "Pages returning a 4xx or 5xx status", r"^http [45]\d\d"),
    ("Error", "Pages that could not be reached", r"^http 0"),
    ("Error", "Pages blocked by a WAF / bot challenge", r"^waf"),
    ("Error", "Circular redirects", r"^circular redirect"),
    ("Error", "Missing title tag", r"^missing title"),
    ("Error", "Duplicate title tags", r"^duplicate title"),
    ("Error", "Multiple title tags", r"^multiple title"),
    ("Error", "Multiple H1 tags", r"^multiple h1"),
    ("Error", "Multiple canonical tags", r"^multiple canonical"),
    ("Error", "Invalid hreflang tags", r"^invalid hreflang|^hreflang tags must"),
    ("Warning", "Missing meta description", r"^missing meta description"),
    ("Warning", "Duplicate meta descriptions", r"^duplicate meta description"),
    ("Warning", "Title too long", r"^title too long"),
    ("Warning", "Title too short", r"^title too short"),
    ("Warning", "Meta description too long", r"^meta description too long"),
    ("Warning", "Missing H1 heading", r"^no h1|^empty h1"),
    ("Warning", "Missing canonical tag", r"^missing canonical"),
    ("Warning", "Duplicate content", r"^duplicate content"),
    ("Warning", "Redirect chains", r"^redirect chain"),
    ("Warning", "Images missing alt text", r"missing alt"),
    ("Warning", "Missing viewport meta tag", r"^missing viewport"),
    ("Warning", "Possible soft 404s", r"soft 404"),
    ("Warning", "Insecure http:// subresources", r"^insecure http"),
    ("Warning", "Invalid JSON-LD structured data", r"^invalid json-ld"),
    ("Warning", "Structured data missing required fields", r"^schema .*(required|postaladdress|no price)"),
    ("Warning", "Noindex combined with a canonical to another URL", r"^conflicting signals"),
    ("Warning", "Broken external links", r"^broken external link", "external"),
    ("Warning", "Pages with no internal links", r"^no internal links|orphan"),
    ("Notice", "Low word count", r"^low word count"),
    ("Notice", "Meta description too short", r"^meta description too short"),
    ("Notice", "Heading levels skipped", r"^heading levels skipped"),
    ("Notice", "Pages set to noindex", r"noindex"),
    ("Notice", "Temporary redirects", r"^temporary redirect"),
    ("Notice", "Title and H1 are identical", r"^title and h1"),
    ("Notice", "Title and meta description are identical", r"^title and meta description"),
    ("Notice", "Images missing width/height", r"width/height"),
    ("Notice", "Viewport not set to width=device-width", r"^viewport meta does not"),
    ("Notice", "hreflang set without x-default", r"x-default"),
)

_TAG_RE = re.compile(r"^\[[A-Za-z ]+\]\s*")
# Trailing "(...)" notes that are the same on every page and say nothing about
# the page itself, e.g. "(>60)" or "(e.g. H1 straight to H3)".
_GENERIC_DETAIL_RE = re.compile(r"^\((e\.g\.|<|>|layout|identical|mobile|error wording)", re.I)


# ── Escaping ────────────────────────────────────────────────────────────────

def report_esc(value) -> str:
    """Escape text for the report, quotes included.

    Crawled URLs and issue text come from the site being audited. Escaping only
    < and > once let a link such as /a'onmouseover='alert(1)'x run JavaScript
    when the report, or the client zip, was opened.
    """
    return _html.escape("" if value is None else str(value), quote=True)


def report_link(url, text=None) -> str:
    """A link for a crawled URL: escaped, and only for http(s) URLs."""
    label = report_esc(url if text is None else text)
    if str(url or "").lower().startswith(("http://", "https://")):
        return (f"<a href='{report_esc(url)}' target='_blank' "
                f"rel='noopener noreferrer'>{label}</a>")
    return label


def _clip(text, n) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _pct(part, whole) -> str:
    if not whole:
        return "0%"
    p = 100.0 * part / whole
    if 0 < p < 1:
        return "<1%"
    return f"{p:.0f}%"


# ── Data ────────────────────────────────────────────────────────────────────

_PAGES_SQL = """
    SELECT id, url, status_code, COALESCE(title, ''), COALESCE(issues, ''),
           word_count, is_indexable, LOWER(COALESCE(meta_robots, '')),
           LOWER(COALESCE(x_robots_tag, '')), crawl_depth, response_time_ms,
           COALESCE(redirect_url, ''), COALESCE(canonical, ''),
           COALESCE(meta_description, '')
    FROM pages
    ORDER BY crawl_depth NULLS LAST, url
"""


def _page_issues(issues_str):
    """[(severity, title, detail, raw_text)] for one page, one entry per issue."""
    out, seen = [], set()
    for part in str(issues_str or "").split("; "):
        items = parse_issues(part)
        if not items:
            continue
        item = items[0]
        key = (item["severity"], item["title"])
        if key in seen:
            continue
        seen.add(key)
        raw = _TAG_RE.sub("", part.strip()).strip()
        out.append((item["severity"], item["title"], item["detail"], raw))
    return out


def _evidence(title, detail, raw, page):
    """What about this page triggered the issue, in a few words."""
    t = title.lower()
    if t.startswith(("title too", "duplicate title", "multiple title", "title and h1")):
        if page["title"]:
            return f"“{_clip(page['title'], 120)}” · {len(page['title'])} chars"
    if t.startswith(("meta description too", "duplicate meta description",
                     "title and meta description")):
        desc = page["meta_description"]
        if desc:
            return f"{len(desc)} chars · “{_clip(desc, 160)}”"
    if t.startswith("low word count") and page["word_count"] is not None:
        return f"{page['word_count']:,} words"
    if (t in ("redirect", "temporary redirect") or re.match(r"http 3\d\d", t)) \
            and page["redirect_url"]:
        return ("link", page["redirect_url"], "→ ")
    if t.startswith("canonicalized") and page["canonical"]:
        return ("link", page["canonical"], "→ ")

    base = raw
    if detail and base.endswith(detail) and _GENERIC_DETAIL_RE.match(detail):
        base = base[: -len(detail)].strip()
    if base.lower() == t:
        return ""
    if base.lower() == f"{t} {detail}".lower():
        return detail.strip("()")
    return _clip(base, 220)


def _page_state(status, noindex, severities):
    if status is None or status == 0 or status >= 400:
        return "broken"
    if 300 <= status < 400:
        return "redirect"
    if noindex:
        return "blocked"
    if "Error" in severities or "Warning" in severities:
        return "issues"
    return "healthy"


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def _live_duplicates(conn, column):
    """URLs sharing a value of `column` with another page.

    Duplicates are written into pages.issues when the crawl is finalised. Until
    then they are derived here, as the Issues dashboard does, so the report
    never under-reports them.
    """
    rows = conn.execute(f"""
        SELECT url FROM pages
        WHERE COALESCE({column}, '') != '' AND {column} IN (
            SELECT {column} FROM pages WHERE COALESCE({column}, '') != ''
            GROUP BY {column} HAVING COUNT(*) > 1)
    """).fetchall()
    return {r[0] for r in rows}


def collect_report_data(conn) -> dict:
    """Read one crawl into the structure render_report() draws.

    `conn` is a DB-API connection to the crawl database (DuckDB).
    """
    rows = conn.execute(_PAGES_SQL).fetchall()

    inlinks = _safe(lambda: {
        r[0]: int(r[1]) for r in conn.execute(
            "SELECT target_url, COUNT(DISTINCT source_page_id) FROM link_edges "
            "WHERE is_internal GROUP BY target_url").fetchall()}, {})

    # Broken outbound links per source page, with the status the target returned.
    broken_ext = defaultdict(list)
    for src_id, target, code in _safe(lambda: conn.execute("""
            SELECT DISTINCT l.source_page_id, l.target_url, e.status_code
            FROM link_edges l JOIN external_links e ON e.url = l.target_url
            WHERE l.is_internal = FALSE
              AND (e.status_code >= 400 OR e.status_code = 0 OR e.status_code IS NULL)
            ORDER BY l.target_url""").fetchall(), []):
        broken_ext[src_id].append((target, code))
    external_checked = bool(_safe(
        lambda: conn.execute("SELECT COUNT(*) FROM external_links").fetchone()[0], 0))

    pages = []
    issues = {}  # (severity, title) -> issue dict
    for (pid, url, status, title, issues_str, word_count, _indexable, robots,
         x_robots, depth, resp_ms, redirect_url, canonical, meta_desc) in rows:
        page = {
            "id": pid, "url": url, "status": status, "title": title,
            "word_count": word_count, "depth": depth,
            "response_ms": resp_ms, "redirect_url": redirect_url,
            "canonical": canonical, "meta_description": meta_desc,
            "noindex": "noindex" in robots or "noindex" in x_robots,
            "inlinks": inlinks.get(url, 0), "issues": [],
        }
        pages.append(page)
        for sev, ititle, detail, raw in _page_issues(issues_str):
            if ititle == "Broken external link" and broken_ext.get(pid):
                ev = [("link", tgt, "", f"HTTP {code}" if code else "No response")
                      for tgt, code in broken_ext[pid]]
            else:
                ev = [_evidence(ititle, detail, raw, page)]
            page["issues"].append((sev, ititle))
            issue = issues.get((sev, ititle))
            if issue is None:
                issue = issues[(sev, ititle)] = {
                    "severity": sev, "title": ititle,
                    "category": _classify_cat(ititle),
                    "guide_key": _guide_key_for(ititle), "rows": [],
                }
            for e in ev:
                issue["rows"].append((page, e))

    # Duplicates not yet tagged by the crawl's finalise step.
    titles_found = {t for (_s, t) in issues}
    by_url = {p["url"]: p for p in pages}
    for column, label, sev, key in (
            ("title", "Duplicate title tag", "Error", "duplicate_title"),
            ("meta_description", "Duplicate meta description", "Warning", "duplicate_desc")):
        if label in titles_found:
            continue
        dup_urls = _safe(lambda c=column: _live_duplicates(conn, c), set())
        if not dup_urls:
            continue
        issue = issues[(sev, label)] = {"severity": sev, "title": label,
                                        "category": _classify_cat(label),
                                        "guide_key": key, "rows": []}
        for u in sorted(dup_urls):
            page = by_url.get(u)
            if page is None:
                continue
            page["issues"].append((sev, label))
            issue["rows"].append((page, _evidence(label, "", label, page)))

    for page in pages:
        page["state"] = _page_state(page["status"], page["noindex"],
                                    {s for s, _t in page["issues"]})

    total = len(pages)
    issue_list = []
    for issue in issues.values():
        issue["pages"] = len({id(p) for p, _e in issue["rows"]})
        issue["share"] = issue["pages"] / total if total else 0
        if issue["title"].lower().startswith("duplicate"):
            # Keep pages that share a title / description next to each other.
            issue["rows"].sort(key=lambda r: (str(r[1]).lower(), r[0]["url"]))
        else:
            issue["rows"].sort(key=lambda r: r[0]["url"])
        issue_list.append(issue)
    sev_rank = {s: i for i, s in enumerate(SEVERITIES)}
    issue_list.sort(key=lambda i: (sev_rank.get(i["severity"], 9), -i["pages"], i["title"]))

    found_titles = [i["title"].lower() for i in issue_list]
    passed = []
    for check in CHECKS:
        sev, label, pattern = check[:3]
        if len(check) > 3 and check[3] == "external" and not external_checked:
            continue
        if not any(re.search(pattern, t) for t in found_titles):
            passed.append({"severity": sev, "title": label})

    state_counts = {k: 0 for k, _l in PAGE_STATES}
    for p in pages:
        state_counts[p["state"]] += 1

    # Share of crawled pages with at least one issue in each category.
    cat_pages = defaultdict(set)
    cat_types = defaultdict(int)
    for issue in issue_list:
        cat_types[issue["category"]] += 1
        for p, _e in issue["rows"]:
            cat_pages[issue["category"]].add(id(p))
    categories = [{"name": c, "pages": len(cat_pages[c]), "types": cat_types[c],
                   "share": (len(cat_pages[c]) / total) if total else 0}
                  for c in CATEGORIES if cat_types[c]]

    totals = {s: sum(i["pages"] for i in issue_list if i["severity"] == s) for s in SEVERITIES}
    return {
        "pages": pages, "issues": issue_list, "passed": passed,
        "state_counts": state_counts, "categories": categories, "totals": totals,
        "total_pages": total,
    }


# ── Rendering ───────────────────────────────────────────────────────────────

_SEV_CLASS = {"Error": "err", "Warning": "warn", "Notice": "note"}
_SEV_PLURAL = {"Error": "Errors", "Warning": "Warnings", "Notice": "Notices"}
_SEV_ICON = {"Error": "✕", "Warning": "!", "Notice": "i"}


def _sev_icon(sev):
    return (f"<span class='ico {_SEV_CLASS.get(sev, 'note')}' aria-hidden='true'>"
            f"{_SEV_ICON.get(sev, 'i')}</span>")


def _sev_pill(sev):
    return f"<span class='pill {_SEV_CLASS.get(sev, 'note')}'>{report_esc(sev)}</span>"


def _status_cell(status):
    if status is None:
        return "<td class='num' data-v='-1'>—</td>"
    cls = "bad" if status == 0 or status >= 400 else ("mid" if status >= 300 else "ok")
    return f"<td class='num' data-v='{int(status)}'><span class='code {cls}'>{int(status)}</span></td>"


def _page_cell(page):
    title = page["title"]
    top = (f"<span class='ptitle'>{report_esc(_clip(title, 90))}</span>" if title
           else "<span class='ptitle muted'>(no title)</span>")
    return (f"<td class='page' data-csv='{report_esc(title)}'>{top}"
            f"{report_link(page['url'])}</td>")


def _evidence_cell(ev):
    if isinstance(ev, tuple) and ev and ev[0] == "link":
        _kind, url, prefix = ev[:3]
        note = f" <span class='muted'>({report_esc(ev[3])})</span>" if len(ev) > 3 and ev[3] else ""
        csv = f"{url} ({ev[3]})" if len(ev) > 3 and ev[3] else url
        return f"<td class='ev' data-csv='{report_esc(csv)}'>{report_esc(prefix)}{report_link(url)}{note}</td>"
    return f"<td class='ev'>{report_esc(ev)}</td>"


def _issue_block(n, issue, total_pages, printable):
    sev = issue["severity"]
    guide = HOW_TO_FIX_GUIDES.get(issue["guide_key"]) or HOW_TO_FIX_GUIDES.get("default", {})
    cap = PRINT_ISSUE_ROW_CAP if printable else ISSUE_ROW_CAP
    rows = issue["rows"]
    shown = rows[:cap]
    has_ev = any(ev for _p, ev in rows)

    trs = []
    for page, ev in shown:
        q = report_esc(f"{page['url']} {page['title']} {ev if isinstance(ev, str) else ev[1]}".lower())
        trs.append(f"<tr class='r' data-url='{report_esc(page['url'])}' data-q='{q}'>"
                   f"{_page_cell(page)}{_evidence_cell(ev) if has_ev else ''}"
                   f"{_status_cell(page['status'])}</tr>")
    more = ""
    if len(rows) > len(shown):
        where = ("the interactive HTML report or the CSV / Excel export" if printable
                 else "the CSV / Excel export in the app")
        more = (f"<p class='muted small'>Showing the first {len(shown):,} of {len(rows):,} rows. "
                f"The full list is in {report_esc(where)}.</p>")

    steps = "".join(f"<li>{report_esc(s)}</li>" for s in guide.get("steps", []))
    fname = re.sub(r"[^a-z0-9]+", "-", issue["title"].lower()).strip("-") or "issue"
    label = "page" if issue["pages"] == 1 else "pages"
    return f"""
<details class='issue {_SEV_CLASS[sev]}' id='issue-{n}' data-sev='{sev}' data-cat='{report_esc(issue['category'])}' data-q='{report_esc(issue['title'].lower())}'{' open' if printable else ''}>
  <summary>{_sev_icon(sev)}<span class='i-title'>{report_esc(issue['title'])}</span>
    <span class='tag'>{report_esc(issue['category'])}</span>
    <span class='i-count'><b>{issue['pages']:,}</b> {label} <span class='muted'>&middot; {_pct(issue['pages'], total_pages)}</span></span>
  </summary>
  <div class='i-body'>
    <div class='about'>
      <h4>About this issue</h4><p>{report_esc(guide.get('why', ''))}</p>
      <h4>How to fix</h4><ol>{steps}</ol>
    </div>
    <div class='affected'>
      <div class='tools'>
        <input type='search' class='tsearch' placeholder='Filter these pages…' aria-label='Filter affected pages'>
        <button type='button' class='btn' data-act='copy'>Copy URLs</button>
        <button type='button' class='btn' data-act='csv'>Download CSV</button>
      </div>
      <table class='data paged' data-page-size='10' data-file='{report_esc(fname)}.csv'>
        <thead><tr><th data-csv-head='Title'>Page</th>{"<th>Details</th>" if has_ev else ""}<th class='num'>Status</th></tr></thead>
        <tbody>{''.join(trs)}</tbody>
      </table>
      <div class='pager'></div>{more}
    </div>
  </div>
</details>"""


def _passed_block(check):
    sev = check["severity"]
    return (f"<div class='issue passed' data-sev='{sev}' data-cat='' "
            f"data-q='{report_esc(check['title'].lower())}'>"
            f"<div class='sumline'><span class='ico ok' aria-hidden='true'>✓</span>"
            f"<span class='i-title'>{report_esc(check['title'])}</span>"
            f"<span class='i-count'><b>0</b> pages</span></div></div>")


def _overview(data, score, grade, breakdown, summary=None):
    total = data["total_pages"]
    sc = data["state_counts"]

    meter_cls = "ok" if score >= 80 else ("mid" if score >= 50 else "bad")
    contrib = ""
    if breakdown:
        contrib = ("<ul class='contrib'>" + "".join(f"<li>{report_esc(b)}</li>" for b in breakdown)
                   + "</ul>")

    segs, legend = [], []
    for key, label in PAGE_STATES:
        n = sc.get(key, 0)
        tip = f"{label}: {n:,} {'page' if n == 1 else 'pages'} ({_pct(n, total)})"
        if n:
            segs.append(f"<a class='seg s-{key}' style='flex-grow:{n}' href='#pages' "
                        f"data-go='pages' data-state='{key}' title='{report_esc(tip)}' "
                        f"aria-label='{report_esc(tip)}'></a>")
        legend.append(
            f"<li><a href='#pages' data-go='pages' data-state='{key}'>"
            f"<span class='sw s-{key}'></span><span class='lg-name'>{report_esc(label)}</span>"
            f"<span class='lg-pct'>{_pct(n, total)}</span><span class='lg-n'>{n:,}</span></a></li>")

    tiles = []
    for sev in SEVERITIES:
        n = data["totals"][sev]
        types = sum(1 for i in data["issues"] if i["severity"] == sev)
        tiles.append(
            f"<a class='tile {_SEV_CLASS[sev]}' href='#issues' data-go='issues' data-sev='{sev}'>"
            f"<span class='t-lbl'>{_sev_icon(sev)} {_SEV_PLURAL[sev]}</span>"
            f"<span class='t-val'>{n:,}</span>"
            f"<span class='t-sub'>{types} issue {'type' if types == 1 else 'types'}</span></a>")

    # Top issues: errors and warnings by reach, topped up with notices.
    ranked = [i for i in data["issues"] if i["severity"] != "Notice"][:8]
    if len(ranked) < 5:
        ranked += [i for i in data["issues"] if i["severity"] == "Notice"][: 5 - len(ranked)]
    idx = {id(i): n for n, i in enumerate(data["issues"])}
    if ranked:
        top_rows = "".join(
            f"<tr class='link-row' data-go='issues' data-issue='issue-{idx[id(i)]}'>"
            f"<td><a href='#issue-{idx[id(i)]}' data-go='issues' data-issue='issue-{idx[id(i)]}'>"
            f"{report_esc(i['title'])}</a></td><td>{_sev_pill(i['severity'])}</td>"
            f"<td class='num'>{i['pages']:,}</td><td class='num muted'>{_pct(i['pages'], total)}</td></tr>"
            for i in ranked)
        top = (f"<table class='data'><thead><tr><th>Issue</th><th>Severity</th>"
               f"<th class='num'>Pages</th><th class='num'>Share</th></tr></thead>"
               f"<tbody>{top_rows}</tbody></table>")
    else:
        top = "<div class='empty'>✓ No issues found. Great job!</div>"

    cats = ""
    if data["categories"]:
        rows = "".join(
            f"<li><a href='#issues' data-go='issues' data-cat='{report_esc(c['name'])}'>"
            f"<span class='m-name'>{report_esc(c['name'])}</span>"
            f"<span class='m-track'><span class='m-fill' style='width:{max(c['share'] * 100, 0.8):.1f}%'></span></span>"
            f"<span class='m-fig'><b>{_pct(c['pages'], total)}</b> of pages "
            f"<span class='muted'>&middot; {c['types']} issue {'type' if c['types'] == 1 else 'types'}</span></span></a></li>"
            for c in data["categories"])
        cats = f"<div class='card'><h3>Issues by category</h3><ul class='meters'>{rows}</ul></div>"

    return f"""
<section id='overview' class='panel' aria-label='Overview'>
  {_summary_card(summary) if summary else ''}
  <div class='grid3'>
    <div class='card'>
      <h3>Site Health</h3>
      <div class='hero'><span class='hero-n'>{score}</span><span class='hero-of'>/100</span>
        <span class='grade {meter_cls}'>{report_esc(grade)}</span></div>
      <div class='meter' role='meter' aria-valuemin='0' aria-valuemax='100' aria-valuenow='{score}' aria-label='Site health'>
        <span class='meter-fill {meter_cls}' style='width:{max(min(score, 100), 0)}%'></span></div>
      {contrib}
      <p class='muted small'>Share of pages affected by each issue family, weighted by severity:
        errors 45%, warnings 25%, noindex 20%, missing alt text 10%.</p>
    </div>
    <div class='card'>
      <h3>Crawled Pages</h3>
      <div class='hero'><span class='hero-n'>{total:,}</span><span class='hero-of'>{'page' if total == 1 else 'pages'}</span></div>
      <div class='segbar'>{''.join(segs)}</div>
      <ul class='legend'>{''.join(legend)}</ul>
    </div>
    <div class='card'>
      <h3>Issues found</h3>
      <div class='tiles'>{''.join(tiles)}</div>
      <p class='muted small'>Each count is the number of pages an issue affects, summed over all issues.
        <span class='screen-only'>Click a number to see those issues.</span></p>
    </div>
  </div>
  <div class='grid2'>
    <div class='card'><h3>Top issues</h3>{top}</div>
    {cats}
  </div>
</section>"""


def _issues_panel(data, printable):
    total = data["total_pages"]
    groups = []
    for sev in SEVERITIES:
        # Ids are the issue's index in data["issues"]; the overview links use them.
        found = [_issue_block(n, issue, total, printable)
                 for n, issue in enumerate(data["issues"]) if issue["severity"] == sev]
        passed = [_passed_block(c) for c in data["passed"] if c["severity"] == sev]
        count = sum(1 for i in data["issues"] if i["severity"] == sev)
        groups.append(
            f"<div class='sev-group' data-sev='{sev}'><h2>{_sev_icon(sev)} {_SEV_PLURAL[sev]}"
            f" <span class='muted'>{count} found &middot; {len(passed)} passed</span></h2>"
            f"{''.join(found)}{''.join(passed)}</div>")
    return f"""
<section id='issues' class='panel' aria-label='Issues'>
  <div class='toolbar'>
    <div class='chips' role='group' aria-label='Severity'>
      <button type='button' class='chip on' data-sev=''>All</button>
      {''.join(f"<button type='button' class='chip' data-sev='{s}'>{_SEV_PLURAL[s]} <span>{sum(1 for i in data['issues'] if i['severity'] == s)}</span></button>" for s in SEVERITIES)}
    </div>
    <select class='catsel' aria-label='Category'><option value=''>All categories</option>
      {''.join(f"<option>{report_esc(c)}</option>" for c in CATEGORIES)}</select>
    <input type='search' class='isearch' placeholder='Search issues…' aria-label='Search issues'>
    <label class='chk'><input type='checkbox' class='showpassed' checked> Show passed checks</label>
    <span class='spacer'></span>
    <button type='button' class='btn' data-act='expand'>Expand all</button>
    <button type='button' class='btn' data-act='collapse'>Collapse all</button>
  </div>
  {''.join(groups)}
  <div class='empty none-match' hidden>No checks match these filters.</div>
</section>"""


def _pages_panel(data, printable):
    pages = data["pages"]
    cap = PRINT_PAGE_ROW_CAP if printable else PAGE_ROW_CAP
    shown = pages[:cap]
    rows = []
    for p in shown:
        cnt = {s: 0 for s in SEVERITIES}
        for s, _t in p["issues"]:
            cnt[s] = cnt.get(s, 0) + 1
        badges = "".join(f"<span class='cnt {_SEV_CLASS[s]}' title='{_SEV_PLURAL[s]}'>{cnt[s]}</span>"
                         for s in SEVERITIES if cnt[s])
        n_issues = sum(cnt.values())
        wc, resp, depth = p["word_count"], p["response_ms"], p["depth"]
        dash = "—"
        wc_txt = f"{wc:,}" if wc is not None else dash
        depth_txt = str(depth) if depth is not None else dash
        resp_txt = f"{resp:,.0f}" if resp else dash
        state_label = dict(PAGE_STATES)[p["state"]]
        q = report_esc(f"{p['url']} {p['title']}".lower())
        severity_rank = cnt["Error"] * 1_000_000 + cnt["Warning"] * 1_000 + cnt["Notice"]
        rows.append(
            f"<tr class='r expandable' data-state='{p['state']}' data-url='{report_esc(p['url'])}' data-q='{q}' tabindex='0'>"
            f"{_page_cell(p)}{_status_cell(p['status'])}"
            f"<td data-v='{p['state']}'><span class='st s-{p['state']}'></span>{report_esc(state_label)}</td>"
            f"<td class='num' data-v='{severity_rank}' data-csv='{n_issues}'>"
            f"{badges or '<span class=muted>0</span>'}</td>"
            f"<td class='num' data-v='{wc if wc is not None else -1}'>{wc_txt}</td>"
            f"<td class='num' data-v='{p['inlinks']}'>{p['inlinks']:,}</td>"
            f"<td class='num' data-v='{depth if depth is not None else -1}'>{depth_txt}</td>"
            f"<td class='num' data-v='{resp if resp is not None else -1}'>{resp_txt}</td>"
            f"</tr>")
        if p["issues"]:
            items = "".join(f"<li>{_sev_icon(s)}{report_esc(t)}</li>" for s, t in p["issues"])
            rows.append(f"<tr class='d'{'' if printable else ' hidden'}><td colspan='8'>"
                        f"<ul class='pissues'>{items}</ul></td></tr>")
    more = ""
    if len(pages) > len(shown):
        more = (f"<p class='muted small'>Showing {len(shown):,} of {len(pages):,} pages. "
                f"Export the crawl from the app for the full list.</p>")
    sc = data["state_counts"]
    chips = "".join(f"<button type='button' class='chip' data-state='{k}'>{report_esc(lbl)} <span>{sc.get(k, 0):,}</span></button>"
                    for k, lbl in PAGE_STATES)
    return f"""
<section id='pages' class='panel' aria-label='Crawled pages'>
  <div class='toolbar'>
    <div class='chips' role='group' aria-label='Page state'>
      <button type='button' class='chip on' data-state=''>All <span>{len(pages):,}</span></button>{chips}
    </div>
    <input type='search' class='tsearch' placeholder='Search URL or title…' aria-label='Search pages'>
    <span class='spacer'></span>
    <button type='button' class='btn' data-act='csv'>Download CSV</button>
  </div>
  <div class='card flush'>
  <table class='data paged sortable pages-table' data-page-size='50' data-file='crawled-pages.csv'>
    <thead><tr><th data-sort='text' data-csv-head='Title'>Page</th><th class='num' data-sort='num'>Status</th>
      <th data-sort='text'>State</th><th class='num' data-sort='num'>Issues</th>
      <th class='num' data-sort='num'>Words</th><th class='num' data-sort='num'>Inlinks</th>
      <th class='num' data-sort='num'>Depth</th><th class='num' data-sort='num'>Response ms</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <div class='pager'></div>
  </div>{more}
  <p class='muted small hint'>Click a row to see that page's issues. Click a column heading to sort.</p>
</section>"""


def _first_sentence(text, n=170) -> str:
    text = " ".join(str(text or "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return _clip(m.group(1) if m else text, n)


def executive_summary(data, score, grade, domain) -> dict:
    """The plain-English summary at the top of the report.

    Returns {"headline", "status", "top"}: one line on the score, one on how
    many pages need work, and up to three issues to fix first (errors and
    warnings by reach, topped up with notices), each with why it matters.
    Built only from the crawl data, so it never says more than the report shows.
    """
    total = data["total_pages"]
    headline = f"{domain} scores {score}/100 ({grade})."
    need = sum(1 for p in data["pages"]
               if any(s in ("Error", "Warning") for s, _t in p["issues"]))
    noun = "page" if total == 1 else "pages"
    if not total:
        status = "No pages were crawled, so there is nothing to score yet."
    elif need:
        status = (f"We checked {total:,} {noun}. {need:,} of them ({_pct(need, total)}) "
                  f"{'has' if need == 1 else 'have'} at least one error or warning to fix.")
    else:
        status = (f"We checked {total:,} {noun} and found no errors or warnings. "
                  f"Keep it that way and recheck after big site changes.")

    ranked = [i for i in data["issues"] if i["severity"] != "Notice"][:3]
    if len(ranked) < 3:
        ranked += [i for i in data["issues"] if i["severity"] == "Notice"][: 3 - len(ranked)]
    index = {id(i): n for n, i in enumerate(data["issues"])}
    top = []
    for issue in ranked:
        guide = HOW_TO_FIX_GUIDES.get(issue["guide_key"]) or HOW_TO_FIX_GUIDES.get("default", {})
        n = issue["pages"]
        top.append({
            "title": issue["title"], "severity": issue["severity"], "pages": n,
            "index": index[id(issue)],
            "where": f"on {n:,} {'page' if n == 1 else 'pages'} ({_pct(n, total)})",
            "why": _first_sentence(guide.get("why", "")),
        })
    return {"headline": headline, "status": status, "top": top}


def _summary_card(summary):
    items = []
    for t in summary["top"]:
        why = f"<br>{report_esc(t['why'])}" if t["why"] else ""
        n = t["index"]
        items.append(
            f"<li>{_sev_icon(t['severity'])}<div>"
            f"<a href='#issue-{n}' data-go='issues' data-issue='issue-{n}'><b>{report_esc(t['title'])}</b></a> "
            f"<span class='muted'>{report_esc(t['where'])}</span>{why}</div></li>")
    fix = f"<h4>Fix these first</h4><ol class='sum-top'>{''.join(items)}</ol>" if items else ""
    return (f"<div class='card summary'><h3>Summary</h3>"
            f"<p class='sum-head'>{report_esc(summary['headline'])}</p>"
            f"<p>{report_esc(summary['status'])}</p>{fix}</div>")


def _cover(*, domain, generated, score, grade, client_name, agency_name, logo_src):
    """The PDF's first page. Only drawn in the printable layout."""
    cls = "ok" if score >= 80 else ("mid" if score >= 50 else "bad")
    logo = (f"<img src='{report_esc(logo_src)}' class='cv-logo' alt='Logo'>" if logo_src else "")
    agency = f"<div class='cv-agency'>{report_esc(agency_name)}</div>" if agency_name else ""
    client = (f"<div class='cv-for'>Prepared for <b>{report_esc(client_name)}</b></div>"
              if client_name else "")
    by = f"<div class='cv-by'>Prepared by {report_esc(agency_name)}</div>" if agency_name else ""
    return f"""
<section class='cover' aria-label='Cover'>
  {logo}{agency}
  <div class='cv-eyebrow'>SEO Site Audit</div>
  <h1 class='cv-site'>{report_esc(domain)}</h1>
  {client}
  <div class='cv-score'><span class='cv-n'>{score}</span><span class='cv-of'>/100</span>
    <span class='grade {cls}'>{report_esc(grade)}</span></div>
  <div class='cv-date'>{report_esc(generated)}</div>
  {by}
</section>"""


def render_report(data, *, domain, generated, score, grade, breakdown=(),
                  agency_name="", logo_src="", version="", printable=False,
                  client_name="", hide_credit=False) -> str:
    """The full HTML document. `printable` lays it out for PDF: a cover page,
    everything expanded, long lists cut short, no script.

    `client_name` adds "Prepared for <client>" to the header and the cover.
    `hide_credit` drops the "Boost It Junior vX" credit from the footer, for
    agencies that hand the report over under their own name only.
    """
    n_issues = len(data["issues"])
    logo = f"<img src='{report_esc(logo_src)}' class='logo' alt='Logo'>" if logo_src else ""
    script = "" if printable else f"<script>{_SCRIPT}</script>"
    cover = (_cover(domain=domain, generated=generated, score=score, grade=grade,
                    client_name=client_name, agency_name=agency_name, logo_src=logo_src)
             if printable else "")
    meta = [f"Generated {report_esc(generated)}"]
    if client_name:
        meta.append(f"Prepared for {report_esc(client_name)}")
    if agency_name:
        meta.append(f"Prepared by {report_esc(agency_name)}")
    if hide_credit:
        footer = " &middot; ".join(
            ([f"Prepared by <strong>{report_esc(agency_name)}</strong>"] if agency_name else [])
            + [report_esc(generated)])
    else:
        footer = (f"Generated by <strong>{report_esc(agency_name or 'Boost It Junior')}</strong>"
                  f" &middot; Boost It Junior v{report_esc(version)} &middot; {report_esc(generated)}")
    summary = executive_summary(data, score, grade, domain)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Site Audit: Full Report — {report_esc(domain)}</title>
<style>{_CSS}</style>
</head>
<body class="{'printable' if printable else ''}">
{cover}
<header class="top">
  <div class="top-in">
    <div>
      <div class="eyebrow">Site Audit: Full Report</div>
      <h1>{report_esc(domain)}</h1>
      <div class="meta">{" &middot; ".join(meta)}</div>
    </div>
    {logo}
  </div>
  <nav class="tabs" role="tablist">
    <a href="#overview" class="tab" data-tab="overview" role="tab">Overview</a>
    <a href="#issues" class="tab" data-tab="issues" role="tab">Issues <span>{n_issues}</span></a>
    <a href="#pages" class="tab" data-tab="pages" role="tab">Crawled Pages <span>{data['total_pages']:,}</span></a>
  </nav>
</header>
<main>
{_overview(data, score, grade, breakdown, summary)}
{_issues_panel(data, printable)}
{_pages_panel(data, printable)}
</main>
<footer>{footer}</footer>
{script}
</body>
</html>"""


_CSS = """
:root{color-scheme:light;--bg:#f4f5f7;--surface:#fff;--text:#191919;--text2:#5f6368;--border:#e3e5e8;
--grid:#e7e7e7;--link:#1a5fd0;--accent:#6a4ce2;
--good:#0aac23;--good-ink:#006c10;--warn:#fbb315;--serious:#f18a59;--crit:#dc3c3d;--note:#257de0;--neutral:#9aa0a6}
*{box-sizing:border-box;margin:0;padding:0}
body{font:14px/1.5 -apple-system,"Segoe UI",system-ui,Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text)}
a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline}
.muted{color:var(--text2)}.small{font-size:12.5px}
.top{background:#111827;color:#fff;position:sticky;top:0;z-index:5}
.top-in{max-width:1240px;margin:0 auto;padding:22px 24px 14px;display:flex;justify-content:space-between;align-items:center;gap:20px}
.eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:#a5b4fc;font-weight:600}
.top h1{font-size:24px;font-weight:700;letter-spacing:-.01em;margin:2px 0}
.meta{color:#cbd5e1;font-size:13px}
.logo{max-height:52px;max-width:180px;object-fit:contain;background:#fff;padding:6px;border-radius:8px}
.tabs{max-width:1240px;margin:0 auto;padding:0 16px;display:flex;gap:4px}
.tab{color:#cbd5e1;padding:10px 14px;border-bottom:3px solid transparent;font-weight:600;font-size:14px}
.tab:hover{color:#fff;text-decoration:none}
.tab[aria-selected=true]{color:#fff;border-bottom-color:#a5b4fc}
.tab span{background:rgba(255,255,255,.14);border-radius:10px;padding:0 7px;font-size:12px;margin-left:4px}
main{max-width:1240px;margin:0 auto;padding:24px}
.panel{margin-bottom:32px;scroll-margin-top:170px}
.js .panel{display:none}.js .panel.active{display:block}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:20px}
.card.flush{padding:0;overflow:hidden}
.card h3{font-size:15px;font-weight:700;margin-bottom:12px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:16px}
.grid2{display:grid;grid-template-columns:3fr 2fr;gap:16px}
@media (max-width:980px){.grid3,.grid2{grid-template-columns:1fr}}
.hero{display:flex;align-items:baseline;gap:6px;margin-bottom:12px}
.hero-n{font-size:48px;font-weight:700;line-height:1;letter-spacing:-.02em}
.hero-of{color:var(--text2);font-size:16px}
.grade{margin-left:auto;font-weight:700;font-size:13px;padding:2px 10px;border-radius:12px;align-self:center}
.grade.ok{background:#e3f6e6;color:var(--good-ink)}.grade.mid{background:#fff3d6;color:#7a4f00}.grade.bad{background:#fde8e8;color:#a51d1e}
.meter{height:10px;background:#eceef1;border-radius:5px;overflow:hidden;margin-bottom:12px}
.meter-fill{display:block;height:100%;border-radius:5px}
.meter-fill.ok{background:var(--good)}.meter-fill.mid{background:var(--warn)}.meter-fill.bad{background:var(--crit)}
.contrib{list-style:none;margin-bottom:8px}.contrib li{font-size:13px;padding:2px 0}
.contrib li::before{content:"\\25B8  ";color:var(--text2)}
.segbar{display:flex;gap:2px;height:14px;margin-bottom:14px}
.seg{display:block;min-width:4px;height:100%}
.seg:first-child{border-radius:4px 0 0 4px}.seg:last-child{border-radius:0 4px 4px 0}.seg:only-child{border-radius:4px}
.seg:hover{filter:brightness(.9)}
.s-healthy{background:var(--good)}.s-issues{background:var(--warn)}.s-redirect{background:var(--note)}
.s-blocked{background:var(--neutral)}.s-broken{background:var(--crit)}
.legend{list-style:none}
.legend a{display:grid;grid-template-columns:14px 1fr 48px 56px;align-items:center;gap:8px;padding:5px 6px;border-radius:6px;color:var(--text)}
.legend a:hover{background:#f1f3f5;text-decoration:none}
.sw{width:12px;height:12px;border-radius:3px}
.lg-pct{color:var(--text2);text-align:right}.lg-n{text-align:right;font-weight:600;font-variant-numeric:tabular-nums}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:10px}
.tile{display:flex;flex-direction:column;border:1px solid var(--border);border-radius:10px;padding:12px;color:var(--text)}
.tile:hover{border-color:#b9bec5;text-decoration:none;background:#fafbfc}
.t-lbl{font-size:12.5px;font-weight:600;display:flex;align-items:center;gap:6px}
.t-val{font-size:30px;font-weight:700;line-height:1.2;font-variant-numeric:tabular-nums}
.t-sub{font-size:12px;color:var(--text2)}
.ico{display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:50%;font-size:11px;font-weight:800;flex:none;color:#fff}
.ico.err{background:var(--crit)}.ico.warn{background:var(--warn);color:#0b0b0b}.ico.note{background:var(--note)}.ico.ok{background:var(--good)}
.pill{display:inline-block;font-size:12px;font-weight:600;padding:1px 9px;border-radius:10px}
.pill.err{background:#fde8e8;color:#a51d1e}.pill.warn{background:#fff3d6;color:#7a4f00}.pill.note{background:#e6f0fc;color:#1b5bb0}
table.data{width:100%;border-collapse:collapse;font-size:13.5px}
table.data th{text-align:left;font-weight:600;font-size:12.5px;color:var(--text2);padding:9px 12px;border-bottom:1px solid var(--border);background:#fafbfc;white-space:nowrap}
table.data td{padding:9px 12px;border-bottom:1px solid #eef0f2;vertical-align:top}
table.data tbody tr.r:hover,tr.link-row:hover{background:#f7f8fa}
.num{text-align:right;font-variant-numeric:tabular-nums}
tr.link-row{cursor:pointer}
td.page{max-width:520px}
td.page a{display:block;word-break:break-all;font-size:12.5px}
.ptitle{display:block;font-weight:500;color:var(--text)}
td.ev{color:var(--text);word-break:break-word;max-width:420px}
td.ev a{word-break:break-all}
.code{font-weight:600;padding:1px 7px;border-radius:6px;font-size:12px}
.code.ok{background:#e3f6e6;color:var(--good-ink)}.code.mid{background:#e6f0fc;color:#1b5bb0}.code.bad{background:#fde8e8;color:#a51d1e}
.empty{padding:16px;background:#ecfdf3;border:1px solid #b7ebc6;color:#05603a;border-radius:8px;font-weight:500}
.meters{list-style:none}
.meters a{display:grid;grid-template-columns:110px 1fr;grid-template-areas:"n t" "n f";column-gap:12px;padding:7px 6px;border-radius:6px;color:var(--text)}
.meters a:hover{background:#f1f3f5;text-decoration:none}
.m-name{grid-area:n;font-weight:600;align-self:center}
.m-track{grid-area:t;height:8px;background:#eceef1;border-radius:4px;overflow:hidden;align-self:end}
.m-fill{display:block;height:100%;background:var(--accent);border-radius:4px}
.m-fig{grid-area:f;font-size:12.5px}
.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-bottom:16px;background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:10px 12px}
.spacer{flex:1}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{border:1px solid var(--border);background:#fff;border-radius:16px;padding:4px 12px;font:inherit;font-size:13px;cursor:pointer;color:var(--text)}
.chip span{color:var(--text2);margin-left:2px}
.chip.on{background:#111827;color:#fff;border-color:#111827}.chip.on span{color:#cbd5e1}
input[type=search],select{font:inherit;font-size:13px;border:1px solid var(--border);border-radius:8px;padding:6px 10px;background:#fff;min-width:200px}
.btn{font:inherit;font-size:13px;border:1px solid var(--border);background:#fff;border-radius:8px;padding:5px 12px;cursor:pointer}
.btn:hover{background:#f1f3f5}
.chk{font-size:13px;display:flex;align-items:center;gap:6px;cursor:pointer}
.sev-group{margin-bottom:24px}
.sev-group h2{font-size:18px;display:flex;align-items:center;gap:8px;margin:0 0 10px}
.sev-group h2 .muted{font-size:13px;font-weight:500}
.issue{background:var(--surface);border:1px solid var(--border);border-radius:10px;margin-bottom:8px;scroll-margin-top:150px}
.issue>summary,.issue .sumline{display:flex;align-items:center;gap:10px;padding:12px 16px;list-style:none}
.issue>summary{cursor:pointer}
.issue>summary::-webkit-details-marker{display:none}
.issue>summary::after{content:"";width:8px;height:8px;border-right:2px solid var(--text2);border-bottom:2px solid var(--text2);transform:rotate(45deg);margin-left:4px;transition:transform .15s}
.issue[open]>summary::after{transform:rotate(-135deg)}
.issue[open]>summary{border-bottom:1px solid var(--border)}
.i-title{font-weight:600;flex:1}
.issue.passed .i-title{font-weight:500;color:var(--good-ink)}
.issue.passed{background:#fbfefb}
.tag{font-size:11.5px;color:var(--text2);border:1px solid var(--border);border-radius:10px;padding:0 8px}
.i-count{white-space:nowrap;font-variant-numeric:tabular-nums}
.i-body{padding:16px;display:grid;grid-template-columns:minmax(240px,1fr) 2.4fr;gap:20px}
@media (max-width:980px){.i-body{grid-template-columns:1fr}}
.about h4{font-size:12.5px;text-transform:uppercase;letter-spacing:.05em;color:var(--text2);margin:0 0 4px}
.about p{margin-bottom:14px}.about ol{padding-left:18px}.about li{margin-bottom:4px}
.affected{min-width:0}
.tools{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px}.tools input{flex:1}
.pager{display:flex;align-items:center;justify-content:flex-end;gap:8px;padding:8px 12px;font-size:12.5px;color:var(--text2)}
.pager:empty{display:none}
.pager button{font:inherit;border:1px solid var(--border);background:#fff;border-radius:6px;padding:2px 10px;cursor:pointer}
.pager button[disabled]{opacity:.4;cursor:default}
.sortable th[data-sort]{cursor:pointer;user-select:none}
.sortable th[aria-sort=ascending]::after{content:" \\25B2";font-size:9px}
.sortable th[aria-sort=descending]::after{content:" \\25BC";font-size:9px}
tr.expandable{cursor:pointer}
tr.r.open{background:#f5f3ff}
tr.d td{background:#faf9ff;padding:8px 16px 12px 28px}
.pissues{list-style:none;columns:2;column-gap:24px}
.pissues li{display:flex;align-items:center;gap:8px;padding:2px 0;break-inside:avoid}
.pissues .ico{width:15px;height:15px;font-size:9px}
.st{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px}
.cnt{display:inline-block;min-width:22px;text-align:center;border-radius:9px;font-size:12px;font-weight:700;padding:0 6px;margin-left:3px}
.cnt.err{background:#fde8e8;color:#a51d1e}.cnt.warn{background:#fff3d6;color:#7a4f00}.cnt.note{background:#e6f0fc;color:#1b5bb0}
.hint{margin-top:8px}
footer{text-align:center;color:var(--text2);font-size:13px;padding:24px;border-top:1px solid var(--border)}
.summary{margin-bottom:16px}.summary p{margin-bottom:6px}
.sum-head{font-size:17px;font-weight:700}
.summary h4{font-size:13px;margin:12px 0 6px;text-transform:uppercase;letter-spacing:.05em;color:var(--text2)}
.sum-top{list-style:none;display:grid;gap:8px}
.sum-top li{display:flex;gap:10px;align-items:flex-start;break-inside:avoid}
.sum-top .ico{flex:none;margin-top:2px}
.cover{display:none}
body.printable .cover{display:flex;flex-direction:column;justify-content:center;align-items:center;
  text-align:center;gap:10px;height:255mm;page-break-after:always;break-after:page}
.cv-logo{max-height:90px;max-width:260px;object-fit:contain;margin-bottom:8px}
.cv-agency{font-size:18px;font-weight:700}
.cv-eyebrow{margin-top:36px;font-size:13px;text-transform:uppercase;letter-spacing:.12em;color:var(--accent);font-weight:700}
.cv-site{font-size:34px;font-weight:800;letter-spacing:-.01em;word-break:break-all}
.cv-for{font-size:16px}
.cv-score{margin-top:28px;display:flex;align-items:baseline;gap:6px}
.cv-n{font-size:64px;font-weight:800;line-height:1}.cv-of{font-size:20px;color:var(--text2)}
.cv-score .grade{margin-left:10px;align-self:center}
.cv-date{margin-top:24px;color:var(--text2)}.cv-by{color:var(--text2)}
body.printable .tabs,body.printable .toolbar,body.printable .tools,body.printable .hint,body.printable .screen-only{display:none}
body.printable .top{position:static}
body.printable .panel{page-break-before:always}body.printable #overview{page-break-before:auto}
@page{size:A4;margin:12mm}
@media print{
  body{background:#fff;font-size:12px}
  .top{position:static}
  .tabs,.toolbar,.tools,.pager,.hint,.screen-only{display:none!important}
  .panel{display:block!important}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .card,.issue,tr{page-break-inside:avoid}
  .sev-group h2{page-break-after:avoid}
  .grid3{grid-template-columns:repeat(3,1fr)}.grid2{grid-template-columns:3fr 2fr}
  .i-body{grid-template-columns:1fr 2fr}
}
"""

_SCRIPT = r"""
(function(){
var d=document;d.documentElement.classList.add('js');
function $$(s,r){return Array.prototype.slice.call((r||d).querySelectorAll(s));}
function norm(s){return (s||'').toLowerCase().trim();}

/* ── Paged, filterable tables ───────────────────────────── */
function Table(t){
  this.t=t;this.size=+t.getAttribute('data-page-size')||25;this.page=0;this.q='';this.extra=null;
  this.rows=$$('tbody>tr.r',t);
  var box=t.parentNode;this.pager=box.querySelector('.pager');
  t._ctl=this;this.render();
}
Table.prototype.visible=function(){
  var q=this.q,ex=this.extra;
  return this.rows.filter(function(r){return (!q||(r.getAttribute('data-q')||'').indexOf(q)>=0)&&(!ex||ex(r));});
};
Table.prototype.render=function(){
  var vis=this.visible(),pages=Math.max(1,Math.ceil(vis.length/this.size));
  if(this.page>=pages)this.page=pages-1;
  var start=this.page*this.size,on=new Set(vis.slice(start,start+this.size));
  this.rows.forEach(function(r){
    var show=on.has(r);r.hidden=!show;
    var nx=r.nextElementSibling;
    if(nx&&nx.classList.contains('d'))nx.hidden=!(show&&r.classList.contains('open'));
  });
  var p=this.pager;if(!p)return;
  while(p.firstChild)p.removeChild(p.firstChild);
  if(!vis.length){p.appendChild(d.createTextNode('No matching pages.'));return;}
  if(vis.length<=this.size&&!this.q&&!this.extra)return;
  var self=this,info=d.createElement('span');
  info.textContent=(start+1)+'–'+Math.min(start+this.size,vis.length)+' of '+vis.length.toLocaleString();
  function btn(txt,dis,go){var b=d.createElement('button');b.type='button';b.textContent=txt;b.disabled=dis;
    b.addEventListener('click',function(){self.page=go;self.render();});return b;}
  p.appendChild(btn('‹ Prev',this.page===0,this.page-1));p.appendChild(info);
  p.appendChild(btn('Next ›',this.page>=pages-1,this.page+1));
};
Table.prototype.sort=function(th){
  var idx=Array.prototype.indexOf.call(th.parentNode.children,th),num=th.getAttribute('data-sort')==='num';
  var dir=th.getAttribute('aria-sort')==='ascending'?-1:1;
  $$('th',th.parentNode).forEach(function(h){h.removeAttribute('aria-sort');});
  th.setAttribute('aria-sort',dir===1?'ascending':'descending');
  function key(r){var c=r.children[idx];var v=c.hasAttribute('data-v')?c.getAttribute('data-v'):c.textContent;
    return num?parseFloat(v)||0:norm(v);}
  this.rows.sort(function(a,b){var x=key(a),y=key(b);return (x<y?-1:x>y?1:0)*dir;});
  var body=this.t.tBodies[0];
  this.rows.forEach(function(r){var nx=r.nextElementSibling;body.appendChild(r);
    if(nx&&nx.classList.contains('d'))body.appendChild(nx);});
  this.page=0;this.render();
};
var tables=$$('table.paged').map(function(t){return new Table(t);});
$$('table.sortable th[data-sort]').forEach(function(th){
  th.addEventListener('click',function(){th.closest('table')._ctl.sort(th);});
});

/* ── CSV and copy ───────────────────────────────────────── */
function cell(c){var v=c.hasAttribute('data-csv')?c.getAttribute('data-csv'):c.textContent;
  v=v.replace(/\s+/g,' ').trim();if(/^[=+\-@]/.test(v))v="'"+v;return '"'+v.replace(/"/g,'""')+'"';}
function csv(t){
  var heads=['URL'].concat($$('thead th',t).map(function(h){return h.getAttribute('data-csv-head')||h.textContent.trim();}));
  var lines=[heads.map(function(h){return '"'+h+'"';}).join(',')];
  t._ctl.visible().forEach(function(r){
    var url='"'+(r.getAttribute('data-url')||'').replace(/"/g,'""')+'"';
    lines.push([url].concat($$('td',r).map(cell)).join(','));
  });
  var blob=new Blob(['﻿'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'});
  var a=d.createElement('a');a.href=URL.createObjectURL(blob);a.download=t.getAttribute('data-file')||'export.csv';
  d.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},500);
}
function copy(text,btn){
  function done(){var o=btn.textContent;btn.textContent='Copied ✓';setTimeout(function(){btn.textContent=o;},1400);}
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(text).then(done,fallback);}else fallback();
  function fallback(){var ta=d.createElement('textarea');ta.value=text;ta.style.position='fixed';ta.style.opacity='0';
    d.body.appendChild(ta);ta.select();try{d.execCommand('copy');done();}catch(e){}ta.remove();}
}
d.addEventListener('click',function(e){
  var b=e.target.closest('button[data-act]');if(!b)return;
  var act=b.getAttribute('data-act');
  var scope=b.closest('.affected')||b.closest('.panel');
  var t=scope&&scope.querySelector('table.paged');
  if(act==='csv'&&t)csv(t);
  else if(act==='copy'&&t)copy(t._ctl.visible().map(function(r){return r.getAttribute('data-url');}).join('\n'),b);
  else if(act==='expand'||act==='collapse')
    $$('#issues details.issue').forEach(function(x){if(!x.hidden)x.open=act==='expand';});
});
$$('.tsearch').forEach(function(inp){
  var scope=inp.closest('.affected')||inp.closest('.panel');var t=scope.querySelector('table.paged');
  inp.addEventListener('input',function(){t._ctl.q=norm(inp.value);t._ctl.page=0;t._ctl.render();});
});

/* ── Issues filters ─────────────────────────────────────── */
var F={sev:'',cat:'',q:'',passed:true};
var issuesPanel=d.getElementById('issues');
function applyIssues(){
  var any=false;
  $$('.sev-group',issuesPanel).forEach(function(g){
    var shown=0;
    $$('.issue',g).forEach(function(el){
      var ok=(!F.sev||el.getAttribute('data-sev')===F.sev)&&(!F.cat||el.getAttribute('data-cat')===F.cat)
        &&(!F.q||el.getAttribute('data-q').indexOf(F.q)>=0)&&(F.passed||!el.classList.contains('passed'))
        &&!(F.cat&&el.classList.contains('passed'));
      el.hidden=!ok;if(ok)shown++;
    });
    g.hidden=!shown;if(shown)any=true;
  });
  issuesPanel.querySelector('.none-match').hidden=any;
  $$('.chip[data-sev]',issuesPanel).forEach(function(c){c.classList.toggle('on',c.getAttribute('data-sev')===F.sev);});
  issuesPanel.querySelector('.catsel').value=F.cat;
}
$$('.chip[data-sev]',issuesPanel).forEach(function(c){
  c.addEventListener('click',function(){F.sev=c.getAttribute('data-sev');applyIssues();});
});
issuesPanel.querySelector('.catsel').addEventListener('change',function(e){F.cat=e.target.value;applyIssues();});
issuesPanel.querySelector('.isearch').addEventListener('input',function(e){F.q=norm(e.target.value);applyIssues();});
issuesPanel.querySelector('.showpassed').addEventListener('change',function(e){F.passed=e.target.checked;applyIssues();});

/* ── Pages filters and row expansion ────────────────────── */
var pagesPanel=d.getElementById('pages'),pt=pagesPanel.querySelector('table.paged')._ctl,pstate='';
pt.extra=function(r){return !pstate||r.getAttribute('data-state')===pstate;};pt.render();
function setState(s){pstate=s||'';pt.page=0;pt.render();
  $$('.chip[data-state]',pagesPanel).forEach(function(c){c.classList.toggle('on',c.getAttribute('data-state')===pstate);});}
$$('.chip[data-state]',pagesPanel).forEach(function(c){
  c.addEventListener('click',function(){setState(c.getAttribute('data-state'));});
});
function toggleRow(r){var nx=r.nextElementSibling;if(!nx||!nx.classList.contains('d'))return;
  r.classList.toggle('open');nx.hidden=!r.classList.contains('open');}
pagesPanel.addEventListener('click',function(e){
  if(e.target.closest('a'))return;var r=e.target.closest('tr.expandable');if(r)toggleRow(r);
});
pagesPanel.addEventListener('keydown',function(e){
  var r=e.target.closest&&e.target.closest('tr.expandable');
  if(r&&(e.key==='Enter'||e.key===' ')){e.preventDefault();toggleRow(r);}
});

/* ── Tabs and cross-links ───────────────────────────────── */
function show(tab){
  if(!d.getElementById(tab)||!d.getElementById(tab).classList.contains('panel'))tab='overview';
  $$('.panel').forEach(function(p){p.classList.toggle('active',p.id===tab);});
  $$('.tab').forEach(function(t){t.setAttribute('aria-selected',t.getAttribute('data-tab')===tab?'true':'false');});
  return tab;
}
function openIssue(id){
  var el=d.getElementById(id);if(!el)return;
  F={sev:'',cat:'',q:'',passed:F.passed};issuesPanel.querySelector('.isearch').value='';applyIssues();
  show('issues');el.open=true;
  setTimeout(function(){el.scrollIntoView({block:'start'});},30);
}
d.addEventListener('click',function(e){
  var a=e.target.closest('[data-go],.tab');if(!a)return;
  if(e.target.closest('td.page a'))return;
  e.preventDefault();
  if(a.classList.contains('tab')){var t=show(a.getAttribute('data-tab'));history.replaceState(null,'','#'+t);window.scrollTo(0,0);return;}
  var go=a.getAttribute('data-go');
  if(go==='issues'){
    if(a.hasAttribute('data-issue')){openIssue(a.getAttribute('data-issue'));history.replaceState(null,'','#'+a.getAttribute('data-issue'));return;}
    F.sev=a.getAttribute('data-sev')||'';F.cat=a.getAttribute('data-cat')||'';F.q='';
    issuesPanel.querySelector('.isearch').value='';applyIssues();
  }else if(go==='pages'){setState(a.getAttribute('data-state'));}
  show(go);history.replaceState(null,'','#'+go);window.scrollTo(0,0);
});
function route(){
  var h=location.hash.slice(1);
  if(/^issue-\d+$/.test(h))openIssue(h);
  else{show(h);setTimeout(function(){window.scrollTo(0,0);},0);}  /* not the section anchor's jump */
}
route();window.addEventListener('hashchange',route);
/* The browser's own jump to #issues / #pages lands after route(); undo it once loaded. */
window.addEventListener('load',function(){if(!/^#issue-\d+$/.test(location.hash))window.scrollTo(0,0);});

window.addEventListener('beforeprint',function(){$$('details.issue').forEach(function(x){x.open=true;});});
})();
"""
