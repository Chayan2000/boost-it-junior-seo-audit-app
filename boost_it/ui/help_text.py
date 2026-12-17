"""Hover help text for the main window, kept in one place so it can be reviewed and tested.

Keys are the internal labels the UI already uses (view labels, stat-card keys,
Treeview heading text), not the display names.
"""

# ── Crawl toolbar and top bar ─────────────────────────────────────────────────
TOOLBAR_HELP = {
    "url": ("The site to audit. Type an address like example.com or paste a full URL. "
            "Local addresses (localhost:8000, 127.0.0.1, 192.168.x.x, *.test) use http://; "
            "everything else uses https://."),
    "pages": ("The most pages this crawl will fetch. Bigger numbers take longer. "
              "Quick Scan uses 50."),
    "depth": ("How many clicks away from the start page to follow links. "
              "0 = only the start page. 5 covers most sites. Quick Scan uses 2."),
    "robots": ("Ticked: skip pages the site's robots.txt asks crawlers to avoid, as Google does. "
               "Untick to audit everything, e.g. a staging site that blocks all bots."),
    "start": ("Crawl the site up to the Pages and Depth limits, then audit every page. "
              "Shortcut: Ctrl+Enter."),
    "quick": "A fast check: up to 50 pages, 2 clicks deep. Good right before a launch.",
    "pause": "Pause the crawl. Click Resume to carry on from where it stopped.",
    "stop": "End the crawl now. Pages fetched so far are kept and audited.",
    "audits": "Open a saved audit, save this one, or clear the current results.",
    "audits_busy": "Not available while a crawl is running.",
    "export": ("Download or share this audit: spreadsheet, HTML or PDF report, "
               "XML sitemap, or a zip bundle for a client."),
    "export_disabled": "Available once a crawl finishes or a saved audit is loaded.",
    "settings": "Crawl speed, user-agent, login details for gated sites, proxy, and report branding.",
    "version": "Click for version details.",
    "domain": "The site in the current audit.",
}

# ── Stat cards (keys match _stat_vars) ────────────────────────────────────────
STAT_HELP = {
    "pages": "Pages fetched in this audit. Click to list them all.",
    "errors": ("Pages with at least one error: a 4xx/5xx status, a failed request, "
               "or an on-page problem marked as an error. Click to list them."),
    "warnings": "Pages with at least one warning (worth fixing, less urgent). Click to list them.",
    "notices": "Pages with at least one notice: suggestions rather than problems. Click to list them.",
    "broken": ("Pages that returned a 4xx/5xx status or could not be loaded at all. "
               "Click to see them in Errors."),
    "no_alt": ("Images with no alt text (a count of images, not pages). "
               "Click to open Images & Alt Text."),
}

SCORE_HELP_INTRO = (
    "Site Score: 100 minus points for the share of scored pages affected by "
    "errors (45%), warnings (25%), noindex (20%) and missing alt text (10%). "
    "Scored pages are the pages that loaded plus broken pages; redirects and "
    "files such as PDFs are left out. On sites under 4 pages, on-page issues "
    "are measured over 4 pages so one issue isn't read as most of the site.\n"
    "80+ Good · 50–79 Needs Work · below 50 Critical."
)

# ── Sidebar views (keys are the internal view labels) ────────────────────────
NAV_HELP = {
    "Issues Dashboard": "Every issue type found, grouped by severity, with how-to-fix steps.",
    "All Pages": "Every crawled URL with its status, title, headings, word count and issue count.",
    "Issues Only": "Only the pages that have at least one issue.",
    "Errors": "Pages with errors: broken pages, failed requests and critical on-page problems.",
    "Warnings": "Pages with warnings: issues worth fixing that are less urgent than errors.",
    "Notices": "Pages with notices: optimisation suggestions.",
    "Meta": "Title and meta description length and problems, plus Open Graph titles.",
    "Headings": "H1, H2 and H3 counts per page, the H1 text, and heading problems.",
    "Images": "Every image found, its alt text, size and problems.",
    "Links": "Redirects and error responses: which URLs redirect (and where to) or fail to load.",
    "Internal Links": "Every link between your own pages, with anchor text and rel attributes.",
    "External Links": ("Links to other sites. Status is filled in when \"Check external links\" "
                       "is on in Settings."),
    "Technical": "Canonical, meta robots, indexability, language and structured data per page.",
    "Sitemaps": "Orphan pages: pages no other crawled page links to.",
    "Duplicates": "Pages sharing the same title, meta description or identical content.",
    "Server Logs": "Import a server access log to see which pages Googlebot and other bots visit.",
    "Pre-Launch Checklist": "Pass/fail checks to run before a site goes live.",
    "Compare Environments": "Compare a staging crawl with the live site: new, removed and changed pages.",
}

# What each sidebar view's number counts (shown under the view's tooltip). The
# number is not always the same as the view's row count: Images counts images,
# Duplicates counts groups, Links counts redirects *and* error pages.
NAV_BADGE_HELP = {
    "Issues Dashboard": "pages with at least one issue",
    "All Pages": "pages crawled",
    "Issues Only": "pages with at least one issue",
    "Errors": "pages with at least one error",
    "Warnings": "pages with at least one warning",
    "Notices": "pages with at least one notice",
    "Meta": "pages with a title or meta description problem",
    "Headings": "pages with a heading problem or not exactly one H1",
    "Images": "images found",
    "Links": "pages that redirect or return an error status",
    "Internal Links": "internal links found",
    "External Links": "external links found",
    "Technical": "pages with an indexability, structured-data, canonical or robots flag",
    "Sitemaps": "orphan pages (no internal links point to them)",
    "Duplicates": "groups of pages sharing a title or meta description",
    "Server Logs": "URLs bots requested that the crawl did not find",
}
# Views whose sidebar entry never shows a number.
NAV_BADGE_SKIP = {"Pre-Launch Checklist", "Compare Environments"}

# Stat-card unit shown next to each number ("4 pages"), singular form.
STAT_UNITS = {
    "pages": "page", "errors": "page", "warnings": "page", "notices": "page",
    "broken": "page", "no_alt": "image",
}

# Plain names for the score families (score_breakdown keys), used for the
# "Main drag" caption next to the Site Score and in its tooltip.
SCORE_FAMILY_NAMES = {
    "errors": "pages with errors",
    "warnings": "pages with warnings",
    "noindex": "noindex pages",
    "no_alt": "pages with images missing alt text",
}

# ── Table column headings (keys are the heading text) ────────────────────────
COLUMN_HELP = {
    "Status": ("HTTP status: 200 OK · 3xx redirect · 404 not found · 5xx server error · "
               "0 = no response (request failed)."),
    "Section": "The first part of the URL path, used to group pages by site section.",
    "Inlinks": "How many internal links point to this page. 0 means it is an orphan.",
    "Depth": "Clicks from the start page. 0 is the start page itself.",
    "Title Len": "Title length in characters. Aim for roughly 30–60.",
    "Desc Len": "Meta description length in characters. Aim for roughly 70–160.",
    "Title Issue": "What is wrong with the title, if anything.",
    "Desc Issue": "What is wrong with the meta description, if anything.",
    "OG Title": "The Open Graph title used when the page is shared on social media.",
    "H1": "Number of H1 headings. Exactly one is best.",
    "H1 Count": "Number of H1 headings. Exactly one is best.",
    "H2 Count": "Number of H2 subheadings.",
    "H3 Count": "Number of H3 subheadings.",
    "Words": "Visible word count. Under 300 is flagged as thin content.",
    "Issues": "Number of issues found on this page.",
    "# Issues": "Number of issues found on this page.",
    "Size": "Image file size (filled in when \"Measure image sizes\" is on in Settings).",
    "Rel": "The link's rel attribute, e.g. nofollow, sponsored, ugc.",
    "Canonical": "The URL this page names as its preferred version (rel=canonical).",
    "Meta Robots": "Robots meta tag, e.g. noindex or nofollow.",
    "Indexable": "Whether search engines are allowed to index the page.",
    "Lang": "The page's declared language (html lang attribute).",
    "Schema": "Whether the page has structured data (JSON-LD).",
    "Schema Types": "Structured data types found, e.g. Product, Article, FAQPage.",
    "Is Orphan": "Yes when no crawled page links here.",
    "Bot Hits": "Requests from search engine bots in the imported log.",
    "Bot Name": "The bot identified from the user-agent.",
    "Bot Variant": "Which version of the bot, e.g. Googlebot Smartphone vs Desktop.",
    "Bot?": "Whether the request came from a known bot.",
    "Bytes": "Response size in bytes.",
    "Last Bot Hit": "When a bot last requested this URL in the imported log.",
    "Change Type": "New, removed or changed between the two environments.",
    "Staging (New)": "The value on the staging crawl.",
    "Live (Old)": "The value on the live crawl.",
}

# Headings that explain themselves and deliberately have no tooltip.
COLUMN_HELP_SKIP = {
    "URL", "TARGET URL", "Target URL", "Source URL", "Image URL", "Path / URL", "URL Path",
    "Title", "PAGE TITLE", "H1 Text", "Alt Text", "Anchor Text", "Redirect To", "Issue",
    "Details", "Timestamp", "IP Address", "User Agent", "Method",
}
