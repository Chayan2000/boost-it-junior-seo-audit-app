"""
log_analyzer.py - Web server access log parsing and bot classification.
Provides robust classification of web crawlers (Googlebot, Bingbot, BingPreview, etc.),
Apache/Nginx Combined and Common Log Format parsing, and orphan page analysis.
"""

import re
from urllib.parse import urlparse

# Static asset extensions that should not be treated as HTML orphan pages
STATIC_EXTENSIONS = {
    "css", "js", "png", "jpg", "jpeg", "gif", "svg", "ico",
    "woff", "woff2", "ttf", "eot", "webp", "avif", "pdf",
    "xml", "txt", "json", "mp4", "zip", "gz", "tar"
}

# Bot detection regex patterns
RE_BING_PREVIEW = re.compile(r"bingpreview", re.IGNORECASE)
RE_BINGBOT = re.compile(r"bingbot|bingpreview", re.IGNORECASE)
RE_GOOGLEBOT_IMG = re.compile(r"googlebot-image", re.IGNORECASE)
RE_GOOGLEBOT_VID = re.compile(r"googlebot-video", re.IGNORECASE)
RE_GOOGLEBOT_NEWS = re.compile(r"googlebot-news", re.IGNORECASE)
RE_GOOGLE_INSPECT = re.compile(r"google-inspectiontool", re.IGNORECASE)
RE_GOOGLEBOT_MOBILE = re.compile(r"googlebot.*(mobile|android)|(mobile|android).*googlebot", re.IGNORECASE)
RE_GOOGLEBOT = re.compile(r"googlebot", re.IGNORECASE)
RE_YANDEX = re.compile(r"yandex", re.IGNORECASE)
RE_BAIDU = re.compile(r"baiduspider", re.IGNORECASE)
RE_DUCKDUCKGO = re.compile(r"duckduckbot", re.IGNORECASE)
RE_AHREFS = re.compile(r"ahrefsbot", re.IGNORECASE)
RE_SEMRUSH = re.compile(r"semrushbot", re.IGNORECASE)
RE_APPLEBOT = re.compile(r"applebot", re.IGNORECASE)
RE_GENERIC_BOT = re.compile(r"bot|spider|crawl|slurp", re.IGNORECASE)

# SQL fragments for database bot detection consistency
BOT_SQL_IS_BOT_EXPR = """(
    LOWER(user_agent) LIKE '%bot%' OR 
    LOWER(user_agent) LIKE '%spider%' OR 
    LOWER(user_agent) LIKE '%crawl%' OR 
    LOWER(user_agent) LIKE '%google-inspectiontool%' OR
    LOWER(user_agent) LIKE '%bingpreview%'
)"""


def classify_bot(user_agent: str) -> tuple[bool, str]:
    """Classify a User-Agent string into (is_bot: bool, bot_name: str).
    
    Fixes DEF-LOG-01: BingPreview crawlers are explicitly classified with
    is_bot = True and bot_name = 'Bingbot'.
    """
    if not user_agent or user_agent.strip() == "-" or not user_agent.strip():
        return False, "Human / Browser"

    ua = user_agent.strip()
    ua_lower = ua.lower()

    # 1. Google variants
    if RE_GOOGLEBOT_IMG.search(ua):
        return True, "Googlebot Image"
    if RE_GOOGLEBOT_VID.search(ua):
        return True, "Googlebot Video"
    if RE_GOOGLEBOT_NEWS.search(ua):
        return True, "Googlebot News"
    if RE_GOOGLE_INSPECT.search(ua):
        return True, "Google InspectionTool"
    if RE_GOOGLEBOT_MOBILE.search(ua):
        return True, "Googlebot Smartphone"
    if RE_GOOGLEBOT.search(ua):
        return True, "Googlebot Desktop"

    # 2. Bingbot & BingPreview (DEF-LOG-01)
    if RE_BINGBOT.search(ua):
        return True, "Bingbot"

    # 3. Other search engine bots
    if RE_YANDEX.search(ua):
        return True, "Yandex"
    if RE_BAIDU.search(ua):
        return True, "Baiduspider"
    if RE_DUCKDUCKGO.search(ua):
        return True, "DuckDuckGo"
    if RE_AHREFS.search(ua):
        return True, "AhrefsBot"
    if RE_SEMRUSH.search(ua):
        return True, "SemrushBot"
    if RE_APPLEBOT.search(ua):
        return True, "Applebot"

    # 4. Generic bots/crawlers
    if RE_GENERIC_BOT.search(ua):
        return True, "Other Bot"

    return False, "Human / Browser"


def is_bot(user_agent: str) -> bool:
    """Return True if user_agent corresponds to a search engine bot or crawler."""
    return classify_bot(user_agent)[0]


def get_bot_name(user_agent: str) -> str:
    """Return the classified bot name for user_agent."""
    return classify_bot(user_agent)[1]


# Regex for Combined Log Format: IP - - [timestamp] "METHOD PATH PROTO" STATUS BYTES "REFERER" "UA"
_RE_COMBINED = re.compile(
    r'^(\S+)\s+\S+\s+\S+\s+\[([^\]]+)\]\s+"([A-Z]+)\s+([^"\s]+)(?:\s+HTTP/[0-9.]+)?(?:.*)?"\s+(\d{3}|-)\s+(\S+)(?:\s+"([^"]*)"\s+"([^"]*)")?',
    re.IGNORECASE
)


def parse_log_line(line: str) -> dict | None:
    """Parse an Apache or Nginx access log line into a structured record."""
    if not line or not line.strip():
        return None

    match = _RE_COMBINED.match(line.strip())
    if not match:
        return None

    ip = match.group(1)
    ts = match.group(2)
    method = match.group(3) or "GET"
    raw_path = match.group(4) or "/"
    raw_status = match.group(5)
    raw_bytes = match.group(6)
    referer = match.group(7) or "-"
    user_agent = match.group(8) or "-"

    status_code = int(raw_status) if raw_status and raw_status.isdigit() else 0
    size_bytes = int(raw_bytes) if raw_bytes and raw_bytes.isdigit() else 0

    bot_flag, bot_name = classify_bot(user_agent)

    return {
        "ip_address": ip,
        "timestamp": ts,
        "method": method,
        "path": raw_path,
        "status_code": status_code,
        "size_bytes": size_bytes,
        "referer": referer,
        "user_agent": user_agent,
        "is_bot": bot_flag,
        "bot_name": bot_name,
        "raw_line": line.strip()
    }


def normalize_path(path_or_url: str) -> str:
    """Normalize a path or URL for accurate orphan matching:
    - Strips query string (?...)
    - Strips fragment (#...)
    - Strips trailing slash (except for root '/')
    """
    if not path_or_url:
        return "/"
    p = path_or_url.strip()
    if p.startswith("http://") or p.startswith("https://"):
        parsed = urlparse(p)
        p = parsed.path
    else:
        p = p.split("?")[0].split("#")[0]

    p = p.rstrip("/")
    return p if p else "/"


def is_static_asset(path: str) -> bool:
    """Check if the given URL or path is a static asset (.css, .webp, .pdf, etc.)."""
    clean = normalize_path(path)
    dot_idx = clean.rfind(".")
    if dot_idx != -1 and dot_idx < len(clean) - 1:
        ext = clean[dot_idx + 1:].lower()
        return ext in STATIC_EXTENSIONS
    return False
