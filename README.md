# Boost It Local — SEO Audit Tool
### Sister project of the Boost It Junior Chrome Extension

A Screaming Frog-style local SEO crawler for Windows. Crawls a whole site on your
own PC (localhost and staging included), stores the crawl in DuckDB, optionally
renders JavaScript with Playwright, and reports issues with how-to-fix guidance.

## Download (Windows)

Get `Boost-It-Junior-Setup-<version>.exe` from the repository's
[Releases](https://github.com/Chayan2000/boost-it-junior-seo-audit-app/releases) page and run it.
It installs per user (no admin prompt) and upgrades an existing install in place.
The installer is not code-signed, so Windows SmartScreen may warn: click
**More info**, then **Run anyway**.

Installers are built by GitHub Actions (`.github/workflows/build-windows-installer.yml`):
publishing a Release tagged `vX.Y.Z` (matching `__version__`) attaches the installer to it,
and "Run workflow" on the Actions tab builds one on demand.

## Working on this from another PC

```
git clone https://github.com/Chayan2000/boost-it-junior-seo-audit-app.git
cd boost-it-junior-seo-audit-app
pip install -r requirements.txt
python main.py
```

Edit, then `git add -A && git commit -m "what changed" && git push`. On the
other PC, `git pull` first. Build output (`dist/`, `build/`, the installer
`.exe`) and crawl databases are not in the repo; rebuild with the steps below.

## How to Run

**Quick launch:**
- Double-click `Launch Boost It Local.bat`

**Or from terminal:**
```
pip install -r requirements.txt
python main.py
```

Playwright is optional. Without it the "Enable JS Rendering" option degrades to
plain HTTP fetching; install it with `pip install playwright && playwright install chromium`.

## How to Build the .exe

The windowed one-file command does **not** match how this app ships. Use the
committed spec (onedir; the `dist/Boost It Junior/` folder is what the installer
packages):

```
pyinstaller "Boost It Junior.spec" --clean -y
```

Then build the installer:

```
ISCC.exe installer\BoostItJunior.iss
```

## Features

| Tab | What It Shows |
|-------------|---------------|
| Issues Dashboard | Severity-grouped issue cards with affected counts and how-to-fix steps |
| All Pages | Every crawled URL: status, title, lengths, H1, word count, inlinks, depth, issues |
| Issues Only / Errors / Warnings / Notices | The crawl filtered by severity |
| Meta | Title + description analysis with length badges |
| Headings | H1/H2/H3 counts, H1 text, missing or duplicate H1 (hidden/template content excluded) |
| Images | Image assets, alt text, lazy/`srcset`/`<picture>` sources, missing dimensions |
| Links | Redirects |
| Internal Links | Anchor text, rel, source and target for every internal link |
| External Links | Outbound links with status (when "check external links" is on) and broken-link flagging |
| Technical | Canonical, meta robots, indexability, lang, schema |
| Sitemaps & Orphans | Pages with no internal links pointing at them |
| Duplicates | Duplicate title, description and **identical-content** groups (case/whitespace-insensitive) |
| Server Logs | Log import, bot classification, Googlebot hits, log-only orphan pages |
| Pre-Launch Checklist | 11 pass/fail gates before a site goes live |
| Compare Environments | Staging vs Live diff: new, removed, changed pages |

## Things you can produce from a crawl

All of these are in the **Export & Share** menu at the bottom of the sidebar
(enabled once a crawl finishes or a saved audit is loaded).

| Output | Menu item |
|---|---|
| CSV / Excel of the current tab, filter and sort | "Export Audit Report (CSV / Excel)" |
| Interactive HTML report: overview, every check with how-to-fix and affected pages, all crawled pages (filter, search, sort, CSV) | "View HTML Report" |
| PDF report: the same report, every issue expanded (rendered with headless Edge/Chrome — no extra install) | "Save Report as PDF" |
| XML sitemap of indexable, self-canonical pages | "Generate XML Sitemap" |
| Client zip bundle | "Share with Client (Zip)" |

The **Audits** menu at the right of the toolbar holds "Saved Crawls…", "Save This
Audit" and "Clear Audit…" (which asks before clearing). While a crawl runs, the
Start / Quick Scan buttons are replaced by Pause / Stop.

Sidebar sections other than Overview can be collapsed; the app remembers which
ones you leave open (`sidebar_open_sections` in `settings.json`).

## Help and text size

Hover over any crawl-bar control, stat card, sidebar view or table heading for a
short explanation; hover over the Site Score for how it is calculated. The text
lives in `boost_it/ui/help_text.py`.

All font sizes go through `boost_it/ui/fonts.py`. To make every bit of text one
point bigger, set `TEXT_BOOST = 1` there.

## SEO Rules Checked Per Page

- **Title**: missing, too short (<30), too long (>60), multiple title tags
- **Meta description**: missing, short (<70), long (>160), duplicate across pages
- **Headings**: missing H1, empty H1, multiple H1s, skipped heading levels
- **Images**: missing alt (lazy-loaded and `srcset` images included), missing `width`/`height`
- **Content**: low word count (<300), title identical to H1, possible soft 404
- **Canonical**: missing, multiple, canonicalised elsewhere, target is 4xx/redirected/noindex, loops
- **Indexing**: noindex via meta or `X-Robots-Tag`, conflicting noindex + canonical
- **hreflang**: missing href, relative URLs, invalid codes, missing `x-default`, missing return links
- **Mobile/protocol**: missing viewport, insecure `http://` subresources on HTTPS
- **Structured data**: invalid JSON-LD, missing required fields per type (Product, Article, FAQ, Breadcrumb, Event, Recipe…), LocalBusiness required/recommended fields and PostalAddress parts
- **Content duplication**: identical normalised page text, duplicate titles/descriptions
- **Crawl**: redirect chains, temporary redirects, circular redirects, WAF/bot challenges, non-HTML resources, broken external links (when enabled)

## How the Site Score Works

The score is **prevalence based**:

```
score = 100 × (1 − Σ weightᵢ × affected_pagesᵢ / scored_pages)
weights: errors 0.45, warnings 0.25, noindex 0.20, missing alt 0.10
```

**Scored pages** are the pages that loaded as HTML plus broken pages (4xx/5xx or
no response). Redirects and non-HTML files (PDFs, images) are left out, and each
`affected_pages` count is taken from the same set, so no share can exceed 100%.
If no page loaded at all, the score shows "No Data".

It measures the *share of pages* affected by each issue family, not raw counts,
so the same per-page defect rate scores the same on a 50-page and an 8,000-page
site. A site where every page carries every defect scores 0.

## Settings That Affect a Crawl

Settings are grouped into **Crawl**, **Network** and **Report** tabs.

| Setting | Effect |
|---|---|
| Concurrency (1–15) | Worker threads |
| Crawl Delay | Seconds slept before each request |
| User-Agent | UA sent with every request (Googlebot/Bingbot presets available) |
| Exclude URLs matching regex | URLs matching the pattern are skipped (use `|` for several) |
| JS Rendering | Render each page with Playwright before parsing (slow; needs Chromium) |
| Measure image sizes | Opt-in per-image HEAD requests, enables the "Large image" rule |
| Respect nofollow | Do not follow `rel=nofollow` / meta robots nofollow links |
| Check external links | After the crawl, resolve up to 500 outbound URLs and flag broken ones |
| Request timeout | Per-request timeout, default 10 s |
| Requests per host at once | Per-host politeness limit, 0 = global concurrency only |
| Verify SSL | Untick to audit staging servers with self-signed certificates |
| HTTP basic auth | Username/password sent on every request (gated staging) |
| Cookie header | Raw `Cookie:` value for session-gated sites |
| Extra headers | Any additional `Name: Value` headers, one per line |
| Proxy URL | Route the crawl through an HTTP proxy |
| Agency name / logo | White-label the HTML/PDF report; the logo is embedded as a data URI so the report renders offline |
