# crawler.py - Threaded BFS web crawler for Boost It Local with curl_cffi Chrome TLS/HTTP2 emulation
import time
import gzip
import zlib
import socket
import ipaddress
import threading
import time
import re
import base64

_CRAWL_DELAY = 0.0
_CRAWL_UA = "Mozilla/5.0"
_CRAWL_REGEX = None
_CRAWL_VERIFY = True
_CRAWL_TIMEOUT = 10
_CRAWL_RESPECT_NOFOLLOW = False
_CRAWL_AUTH_HEADER = ""
_CRAWL_EXTRA_HEADERS = {}
_CRAWL_PROXY = ""
_CRAWL_PER_HOST = 0

import queue

import threading
_pw_local = threading.local()
_pw_instances = []
_pw_lock = threading.Lock()

def get_pw_context(ua):
    if not hasattr(_pw_local, 'pw'):
        try:
            from playwright.sync_api import sync_playwright
            _pw_local.pw = sync_playwright().start()
            _pw_local.browser = _pw_local.pw.chromium.launch(headless=True)
            _pw_local.context = _pw_local.browser.new_context(user_agent=ua)
            with _pw_lock:
                _pw_instances.append((_pw_local.pw, _pw_local.browser))
        except Exception as e:
            logger.error(f"Failed to start Playwright: {e}")
            global _PW_LAST_ERROR
            _PW_LAST_ERROR = f"{type(e).__name__}: {e}"
            return None
    return _pw_local.context


# Set when Playwright is requested but cannot start, so the UI can say so once
# instead of silently crawling static HTML (the old behaviour that made
# "JS rendering does nothing" invisible).
_PW_LAST_ERROR = None
_PW_WARNED = False

def _close_thread_playwright():
    """Close the Playwright browser owned by the *calling* thread (sync API is thread-bound)."""
    pw = getattr(_pw_local, "pw", None)
    browser = getattr(_pw_local, "browser", None)
    for closer in (getattr(browser, "close", None), getattr(pw, "stop", None)):
        if closer:
            try:
                closer()
            except Exception:
                pass
    for attr in ("pw", "browser", "context"):
        if hasattr(_pw_local, attr):
            delattr(_pw_local, attr)
    with _pw_lock:
        _pw_instances[:] = [(p, b) for p, b in _pw_instances if p is not pw]


def cleanup_playwright():
    """Best-effort cleanup from a non-owner thread (kept for backward compatibility)."""
    with _pw_lock:
        for pw, browser in _pw_instances:
            try:
                browser.close()
                pw.stop()
            except Exception:
                pass
        _pw_instances.clear()


import concurrent.futures
import urllib.parse
import xml.etree.ElementTree as ET
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup
from curl_cffi import requests
from curl_cffi.requests.errors import CurlError
from curl_cffi.requests.exceptions import RequestException, TooManyRedirects
from auditor import audit_page
import logging

logger = logging.getLogger(__name__)

_stop_event = threading.Event()
_pause_event = threading.Event()

# SSRF guard (SEC-NET-01 / CWE-918)
def _is_safe_target_host(hostname: str, allow_local: bool = True) -> bool:
    """Return True only if hostname resolves to a routable IP.
    By default, allows loopback (localhost/127.x) so users can audit local
    dev servers. Blocks cloud-metadata (169.254.169.254), multicast, and
    other reserved ranges that serve no legitimate audit purpose.
    """
    try:
        ip_str = socket.gethostbyname(hostname)
        ip = ipaddress.ip_address(ip_str)
        # Always block cloud metadata endpoint
        if ip_str == "169.254.169.254":
            return False
        # Optionally allow loopback for local server auditing
        if allow_local and (ip.is_loopback or hostname in ("localhost", "127.0.0.1")):
            return True
        return not (
            ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
        )
    except Exception:
        # If we can't resolve, block it to be safe
        return False

def pause_crawl():
    _pause_event.set()

def resume_crawl():
    _pause_event.clear()


SITEMAP_MAX_UNZIPPED = 50_000_000


def _gunzip_capped(data: bytes, limit: int = SITEMAP_MAX_UNZIPPED) -> bytes:
    """Gunzip at most `limit` bytes of output (gzip-bomb guard, CWE-409).

    gzip.decompress() inflates everything before any size check can run: a 0.3 MB
    file of zeros became 300 MB in memory, so a 10 MB sitemap.xml.gz (the download
    cap) could need ~10 GB and crash the app. A decompressobj with max_length stops
    at the limit instead.
    """
    return zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data, limit)


def _normalize_url(url: str) -> str:
    try:
        p = urlparse(url.strip())
        scheme = p.scheme.lower()
        netloc = p.netloc.lower()
        if (scheme == "http" and netloc.endswith(":80")) or (scheme == "https" and netloc.endswith(":443")):
            netloc = netloc.rsplit(":", 1)[0]
        path = p.path or "/"
        if not path.startswith("/"):
            path = "/" + path
        return f"{scheme}://{netloc}{path}{('?' + p.query) if p.query else ''}"
    except Exception:
        return url


ROBOTS_USER_AGENT = "BoostItLocal"

# Characters left as-is when normalising a path or pattern for comparison. Anything
# else (spaces, non-ASCII) is percent-encoded on both sides, per RFC 9309 §2.2.2.
_ROBOTS_SAFE = "/?=&*$:@!,;+%-._~'()[]#"


def _robots_normalise(value: str) -> str:
    return urllib.parse.quote(value, safe=_ROBOTS_SAFE)


def _parse_robots_groups(robots_txt: str):
    """Parse robots.txt into [(user_agents, [(allow, pattern), ...]), ...].

    Consecutive User-agent lines share one group; a User-agent line that follows
    rules starts a new group. Directive names are case-insensitive, # starts a
    comment anywhere on a line, and unknown or malformed lines are ignored.
    """
    groups = []
    agents, rules, last_was_agent = [], [], False
    for raw in (robots_txt or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if not last_was_agent and agents:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
            last_was_agent = True
        elif key in ("allow", "disallow"):
            last_was_agent = False
            if not agents:
                continue          # rule outside any group
            if not value:
                continue          # "Disallow:" with no path allows everything
            rules.append((key == "allow", _robots_normalise(value)))
        else:
            # Sitemap, Crawl-delay, Host, ... do not end a group's user-agent list
            # (Sitemap is not group-specific) and are not access rules.
            if key not in ("sitemap",):
                last_was_agent = False
    if agents:
        groups.append((agents, rules))
    return groups


def _compile_robots_rule(pattern: str):
    """Return a callable(path) -> bool for one Allow/Disallow pattern.

    '*' matches any sequence of characters and a trailing '$' anchors the end
    (RFC 9309 §2.2.3). Plain prefixes use startswith, which keeps 2,000-rule files fast.
    """
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    if "*" not in body and not anchored:
        return lambda path, p=body: path.startswith(p)
    regex = "^" + ".*".join(re.escape(part) for part in body.split("*")) + ("$" if anchored else "")
    compiled = re.compile(regex)
    return lambda path, c=compiled: c.match(path) is not None


def _build_robots_checker(robots_txt: str, start_origin: str = "", user_agent: str = ROBOTS_USER_AGENT):
    """Return is_allowed(url_or_path) following RFC 9309.

    * The group(s) naming our user-agent product token win over the '*' group(s);
      several groups for the same agent are combined.
    * Rules match against the path *and* query string, with '*' and '$' wildcards.
    * The longest matching pattern wins; on a tie, Allow wins.
    * /robots.txt itself is always allowed; no matching rule means allowed.

    Python's urllib.robotparser, used before, supports none of the wildcards and
    takes the first matching rule, so "Disallow: /*?sort=" never matched anything
    and the crawler fetched URLs the site asked it to skip.
    """
    token = (user_agent or ROBOTS_USER_AGENT).split("/")[0].strip().lower()
    groups = _parse_robots_groups(robots_txt)
    specific = [r for agents, r in groups if any(a.split("/")[0].strip() == token for a in agents)]
    generic = [r for agents, r in groups if "*" in agents]
    chosen = specific or generic
    rules = [(allow, len(pattern), _compile_robots_rule(pattern))
             for rule_list in chosen for allow, pattern in rule_list]

    def is_allowed(url_or_path: str) -> bool:
        try:
            if url_or_path.startswith(("http://", "https://")):
                p = urlparse(url_or_path)
                path = (p.path or "/") + (("?" + p.query) if p.query else "")
            else:
                path = url_or_path if url_or_path.startswith("/") else "/" + url_or_path
            if path == "/robots.txt":
                return True
            path = _robots_normalise(path)
            best_len, best_allow = -1, True
            for allow, length, matches in rules:
                if length < best_len or (length == best_len and best_allow):
                    continue      # cannot beat the current winner (Allow wins ties)
                if matches(path):
                    best_len, best_allow = length, allow
            return best_allow
        except Exception:
            return True
    return is_allowed


class PooledSession(requests.Session):
    """
    Thread-safe curl_cffi Session that tracks all thread-local Curl handles
    across worker threads and closes them cleanly upon close().
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._all_curls = set()
        self._curls_lock = threading.Lock()

    @property
    def curl(self):
        c = super().curl
        with self._curls_lock:
            self._all_curls.add(c)
        return c

    def close(self) -> None:
        self._closed = True
        with self._curls_lock:
            curls_to_close = list(self._all_curls)
            self._all_curls.clear()
        for c in curls_to_close:
            try:
                c.close()
            except Exception:
                pass
        curr_curl = getattr(self._local, "curl", None)
        if curr_curl:
            try:
                curr_curl.close()
            except Exception:
                pass
            self._local.curl = None


def create_pooled_session(concurrency: int, impersonate: str = "chrome120",
                          verify: bool = True) -> requests.Session:
    """
    Creates a curl_cffi Session that emulates Chrome TLS/HTTP2 fingerprints.
    curl_cffi automatically manages thread-local curl handles (use_thread_local_curl=True),
    connection pooling, Brotli/gzip decompression, and authentic browser headers.

    `verify=False` allows auditing staging servers with self-signed certificates,
    which is a first-class use case for this tool.
    """
    kwargs = dict(impersonate=impersonate, retry=2, discard_cookies=True)
    try:
        session = PooledSession(verify=verify, **kwargs)
    except TypeError:
        # Older curl_cffi builds do not accept verify= in the constructor
        session = PooledSession(**kwargs)
        try:
            session.verify = verify
        except Exception:
            pass
    return session


def crawl(start_url: str, max_pages: int, max_depth: int,
          respect_robots: bool, concurrency: int,
          db_engine, ui_queue, on_done, settings=None):
    """
    Start a BFS crawl in a background thread using ThreadPoolExecutor.
    """
    if settings is None:
        settings = {}
    _stop_event.clear()
    _pause_event.clear()
    thread = threading.Thread(
        target=_crawl_worker,
        args=(start_url, max_pages, max_depth, respect_robots, concurrency, db_engine, ui_queue, on_done, settings),
        daemon=True,
    )
    thread.start()
    return thread


def stop_crawl():
    _stop_event.set()


def _apply_crawl_settings(settings):
    """Push user settings (User-Agent, crawl delay, regex ignore) into the module state.

    These globals were previously never updated, so the Settings dialog values
    for those three options had no effect on a crawl.
    """
    global _CRAWL_DELAY, _CRAWL_UA, _CRAWL_REGEX, _CRAWL_VERIFY, _CRAWL_TIMEOUT, _CRAWL_RESPECT_NOFOLLOW
    global _CRAWL_AUTH_HEADER, _CRAWL_EXTRA_HEADERS, _CRAWL_PROXY, _CRAWL_PER_HOST
    settings = settings or {}
    try:
        _CRAWL_DELAY = max(0.0, float(settings.get("crawl_delay", 0.0) or 0.0))
    except (TypeError, ValueError):
        _CRAWL_DELAY = 0.0
    ua = str(settings.get("user_agent", "") or "").strip()
    _CRAWL_UA = ua or "Mozilla/5.0"
    pattern = str(settings.get("regex_ignore", "") or "").strip()
    _CRAWL_REGEX = None
    if pattern:
        try:
            _CRAWL_REGEX = re.compile(pattern)
        except re.error as exc:
            logger.warning("Invalid ignore regex %r: %s", pattern, exc)

    _CRAWL_VERIFY = bool(settings.get("verify_ssl", True))
    try:
        _CRAWL_TIMEOUT = max(1, int(float(settings.get("request_timeout", 10) or 10)))
    except (TypeError, ValueError):
        _CRAWL_TIMEOUT = 10
    _CRAWL_RESPECT_NOFOLLOW = bool(settings.get("respect_nofollow", False))

    # ── Authentication / headers / proxy (gated staging sites) ────────────────
    _CRAWL_EXTRA_HEADERS = {}
    for line in str(settings.get("custom_headers", "") or "").splitlines():
        if ":" in line:
            name, value = line.split(":", 1)
            name, value = name.strip(), value.strip()
            if name and value:
                _CRAWL_EXTRA_HEADERS[name] = value

    cookie = str(settings.get("cookie_header", "") or "").strip()
    if cookie:
        _CRAWL_EXTRA_HEADERS["Cookie"] = cookie

    user = str(settings.get("basic_auth_user", "") or "").strip()
    password = str(settings.get("basic_auth_pass", "") or "")
    _CRAWL_AUTH_HEADER = ""
    if user:
        token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        _CRAWL_AUTH_HEADER = f"Basic {token}"

    _CRAWL_PROXY = str(settings.get("proxy_url", "") or "").strip()
    try:
        _CRAWL_PER_HOST = max(0, int(float(settings.get("per_host_concurrency", 0) or 0)))
    except (TypeError, ValueError):
        _CRAWL_PER_HOST = 0


def _configure_session(session):
    """Apply UA, auth, extra headers and proxy to any session-like object."""
    try:
        session.headers.update({"User-Agent": _CRAWL_UA})
        if _CRAWL_AUTH_HEADER:
            session.headers.update({"Authorization": _CRAWL_AUTH_HEADER})
        if _CRAWL_EXTRA_HEADERS:
            session.headers.update(_CRAWL_EXTRA_HEADERS)
        if _CRAWL_PROXY:
            session.proxies = {"http": _CRAWL_PROXY, "https": _CRAWL_PROXY}
    except Exception:
        pass
    return session


def _crawl_worker(start_url, max_pages, max_depth, respect_robots, concurrency, db_engine, ui_queue, on_done, settings=None):
    _apply_crawl_settings(settings)
    global _PW_WARNED

    # Tell the user up front when JS rendering was requested but cannot work,
    # instead of silently crawling static HTML for the whole run.
    if settings and settings.get("js_rendering"):
        try:
            import playwright.sync_api  # noqa: F401
        except Exception:
            if ui_queue:
                ui_queue.put({"type": "STATUS",
                              "msg": "⚠ JS rendering unavailable (Playwright not installed) — crawling static HTML."})
            settings = dict(settings)
            settings["js_rendering"] = False
    try:
        parsed = urlparse(start_url.strip())
        start_origin = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
        initial_domain = parsed.netloc.lower()
    except Exception:
        on_done(0, False)
        return

    # SSRF guard: block crawling of private/internal IPs (SEC-NET-01 / CWE-918)
    hostname = parsed.hostname or ""
    if hostname and not _is_safe_target_host(hostname):
        ui_queue.put({"type": "STATUS", "msg": f"⚠ Blocked: '{hostname}' resolves to a private/internal IP address."})
        on_done(0, False)
        return

    session = create_pooled_session(concurrency, verify=_CRAWL_VERIFY)
    _configure_session(session)

    fallback_session = _configure_session(requests.Session(impersonate="safari15_5"))
    plain_session = _configure_session(requests.Session())

    allowed_origins = {start_origin}
    allowed_domains = {initial_domain}
    if initial_domain.startswith("www."):
        allowed_domains.add(initial_domain[4:])
    else:
        allowed_domains.add("www." + initial_domain)

    visited = set()
    bfs_queue = queue.Queue()
    normalized_start = _normalize_url(start_url)
    bfs_queue.put((normalized_start, 0))
    visited.add(normalized_start)

    is_allowed = lambda path: True
    sitemap_urls = set()

    # robots.txt is always fetched: it is the canonical place to advertise
    # sitemaps, and decoupling that from "respect robots.txt" means turning
    # robots off (routine when auditing your own staging) no longer silently
    # disables sitemap discovery.
    try:
        r = session.get(f"{start_origin}/robots.txt", timeout=_CRAWL_TIMEOUT)
        if r.ok:
            if respect_robots:
                is_allowed = _build_robots_checker(r.text, start_origin)
            for line in r.text.splitlines():
                comment_idx = line.find("#")
                if comment_idx != -1:
                    line = line[:comment_idx]
                line = line.strip()
                if line.lower().startswith("sitemap:"):
                    sm_url = line.split(":", 1)[1].strip()
                    if sm_url:
                        sitemap_urls.add(sm_url)
    except Exception:
        pass

    sitemap_urls.add(f"{start_origin}/sitemap.xml")

    # Preload URLs from sitemaps with recursion and decompression support
    pending_sitemaps = list(sitemap_urls)
    visited_sitemaps = set()
    MAX_SITEMAPS = 50

    while pending_sitemaps and len(visited) < max_pages and len(visited_sitemaps) < MAX_SITEMAPS:
        if _stop_event.is_set():
            break
        sm_url = pending_sitemaps.pop(0)
        if sm_url in visited_sitemaps:
            continue
        visited_sitemaps.add(sm_url)

        try:
            r = session.get(sm_url, timeout=_CRAWL_TIMEOUT, stream=True)
            try:
                c_type = (r.headers.get("content-type") or "").lower()
                is_sitemap_target = (
                    "xml" in c_type
                    or "gzip" in c_type
                    or sm_url.endswith(".xml")
                    or sm_url.endswith(".xml.gz")
                    or sm_url.endswith(".gz")
                )
                if r.ok and is_sitemap_target:
                    chunks = []
                    size = 0
                    for chunk in r.iter_content():
                        if _stop_event.is_set():
                            break
                        chunks.append(chunk)
                        size += len(chunk)
                        if size > 10_000_000:  # 10MB limit for sitemap parsing
                            break
                    raw_bytes = b"".join(chunks)
                    if raw_bytes.startswith(b"\x1f\x8b") or sm_url.endswith(".gz"):
                        try:
                            raw_bytes = _gunzip_capped(raw_bytes)
                        except Exception:
                            pass
                    try:
                        root = ET.fromstring(raw_bytes)
                    except Exception:
                        continue

                    for elem in root.iter():
                        if len(visited) >= max_pages or _stop_event.is_set():
                            break
                        tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                        if tag == "url":
                            loc = None
                            for child in elem:
                                c_tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                                if c_tag == "loc" and child.text:
                                    loc = child.text.strip()
                                    break
                            if loc:
                                s_url = _normalize_url(loc)
                                s_p = urlparse(s_url)
                                s_origin = f"{s_p.scheme.lower()}://{s_p.netloc.lower()}"
                                s_domain = s_p.netloc.lower()
                                path_with_query = s_p.path + (("?" + s_p.query) if s_p.query else "")
                                if (s_domain in allowed_domains or s_origin in allowed_origins) and is_allowed(path_with_query) and s_url not in visited:
                                    if len(visited) < max_pages:
                                        visited.add(s_url)
                                        # Depth 1, not 0: only the seed is depth 0.
                                        # Queuing sitemap URLs at depth 0 made every
                                        # sitemap page look like the home page, made
                                        # the depth limit meaningless (depth < max_depth
                                        # was always true), and made orphan detection
                                        # impossible because it skips crawl_depth == 0.
                                        bfs_queue.put((s_url, 1))
                        elif tag == "sitemap":
                            s_loc = None
                            for child in elem:
                                c_tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                                if c_tag == "loc" and child.text:
                                    s_loc = child.text.strip()
                                    break
                            if s_loc:
                                sub_sm_url = _normalize_url(s_loc)
                                sub_p = urlparse(sub_sm_url)
                                sub_origin = f"{sub_p.scheme.lower()}://{sub_p.netloc.lower()}"
                                sub_domain = sub_p.netloc.lower()
                                if (sub_domain in allowed_domains or sub_origin in allowed_origins) and sub_sm_url not in visited_sitemaps:
                                    pending_sitemaps.append(sub_sm_url)
            finally:
                if hasattr(r, 'close'):
                    r.close()
        except Exception:
            pass

    lock = threading.Lock()
    crawled_count = 0

    # ── Per-host politeness ───────────────────────────────────────────────────
    # A global delay does not stop four threads hammering one host at once.
    _host_sems = {}
    _host_sems_guard = threading.Lock()

    def _host_slot(u):
        if _CRAWL_PER_HOST <= 0:
            return None
        host = (urlparse(u).netloc or "").lower()
        with _host_sems_guard:
            sem = _host_sems.get(host)
            if sem is None:
                sem = threading.Semaphore(_CRAWL_PER_HOST)
                _host_sems[host] = sem
        return sem

    def _get(sess, u):
        sem = _host_slot(u)
        if sem is not None:
            sem.acquire()
        try:
            return sess.get(u, timeout=_CRAWL_TIMEOUT, allow_redirects=True,
                            max_redirects=10, stream=True)
        finally:
            if sem is not None:
                sem.release()

    def fetch_page(url, depth):
        if _CRAWL_DELAY > 0:
            time.sleep(_CRAWL_DELAY)
        if _CRAWL_REGEX and _CRAWL_REGEX.search(url):
            logger.info(f"Skipping {url} due to regex ignore pattern.")
            return None
        nonlocal crawled_count
        if _stop_event.is_set():
            return

        status_code = 0
        html = ""
        final_url = url
        resp_headers = None
        ttfb_ms = 0.0
        response_time_ms = 0.0
        is_redirect = False
        is_redirect_loop = False
        is_waf_challenge = False
        is_html_resp = True
        content_type_seen = ""
        row_issues = []
        error_text = ""

        start_time = time.perf_counter()

        try:
            resp = _get(session, url)
            
            # Fallback mechanism if the default chrome120 fingerprint is blocked by a WAF (e.g. Cloudflare / Sucuri)
            if resp.status_code in (403, 503):
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    try:
                        fallback = _get(fallback_session, url)
                        if fallback.status_code < 400 or fallback.status_code == 404:
                            resp.close()
                            resp = fallback
                        else:
                            fallback.close()
                            # Try with no impersonation as a last resort
                            fallback_plain = _get(plain_session, url)
                            if fallback_plain.status_code < 400 or fallback_plain.status_code == 404:
                                resp.close()
                                resp = fallback_plain
                            else:
                                fallback_plain.close()
                    except Exception:
                        pass

            try:
                final_url = resp.url
                resp_headers = resp.headers
                ttfb_ms = round(resp.elapsed.total_seconds() * 1000.0, 2)

                # Check if this request followed redirects (DEF-NET-02)
                if resp.history:
                    is_redirect = True
                    status_code = resp.history[0].status_code
                    redir_target = resp.history[0].headers.get("Location")
                    if redir_target:
                        final_url = urljoin(url, redir_target)
                    else:
                        final_url = resp.url
                    # Multi-hop detection
                    if len(resp.history) > 1:
                        chain_str = " -> ".join([f"[{h.status_code}] {h.url}" for h in resp.history]) + f" -> [{resp.status_code}] {resp.url}"
                        row_issues.append(f"[Warning] Redirect chain ({len(resp.history)} hops): {chain_str}")
                    # 302 detection
                    for hop in resp.history:
                        if hop.status_code in (302, 307):
                            row_issues.append("[Notice] Temporary Redirect")
                            break
                else:
                    status_code = resp.status_code

                content_type = (resp.headers.get("content-type") or "").lower()
                is_html = "text/html" in content_type or "application/xhtml+xml" in content_type
                is_html_resp = is_html
                content_type_seen = content_type.split(";")[0].strip()

                chunks = []
                size = 0
                # Binary assets (images, PDFs, .exe, media) need their status and
                # headers but not their bytes. Reading them at all was the cause
                # of the 57 MB installer download incident; read_body keeps the
                # 256 KB over-read for document-ish payloads and unknown types.
                read_body = is_html or not is_redirect and (
                    not content_type.strip()
                    or content_type.startswith("text/")
                    or "xml" in content_type
                    or "json" in content_type
                )
                if read_body:
                    for chunk in resp.iter_content():
                        if _stop_event.is_set():
                            break
                        chunks.append(chunk)
                        size += len(chunk)
                        if is_html and size > 2_000_000:  # Cap HTML parsing at 2MB
                            break
                        if not is_html and size > 256_000:  # Cap other assets at 256KB
                            break

                total_elapsed_ms = (time.perf_counter() - start_time) * 1000.0
                response_time_ms = round(total_elapsed_ms, 2)

                if _stop_event.is_set():
                    return

                # For redirect hops: do not treat destination body as redirect's HTML (prevents duplicate titles)
        

                if is_redirect:
                    html = ""
                elif is_html:
                    if settings.get("js_rendering", False):
                        try:
                            pw_ctx = get_pw_context(_CRAWL_UA)
                            if pw_ctx:
                                pw_page = pw_ctx.new_page()
                                pw_page.goto(final_url, wait_until="networkidle", timeout=15000)
                                html = pw_page.content()
                                pw_page.close()
                        except Exception as e:
                            logger.error(f"Playwright error for {url}: {e}")
                            if not _PW_WARNED:
                                _PW_WARNED = True
                                if ui_queue:
                                    ui_queue.put({"type": "STATUS",
                                                  "msg": f"⚠ JS rendering failed ({type(e).__name__}) — fell back to static HTML."})
                            
                    if not html:
                        enc = resp.encoding or getattr(resp, "apparent_encoding", None) or "utf-8"
                        raw_bytes = b"".join(chunks)
                        try:
                            html = raw_bytes.decode(enc, errors="replace")
                        except Exception:
                            html = raw_bytes.decode("utf-8", errors="replace")

                # Boundary confinement (DEF-NET-01):
                # Verify destination origin against initial target before expanding allowed domains
                if final_url:
                    f_p = urlparse(final_url)
                    f_origin = f"{f_p.scheme.lower()}://{f_p.netloc.lower()}"
                    f_domain = f_p.netloc.lower()
                    f_host = f_domain.split(":")[0]
                    init_host = initial_domain.split(":")[0]
                    is_canonical_alias = (
                        f_domain in allowed_domains
                        or f_host == init_host
                        or f_host == f"www.{init_host}"
                        or (init_host.startswith("www.") and f_host == init_host[4:])
                    )
                    if is_canonical_alias:
                        with lock:
                            allowed_origins.add(f_origin)
                            allowed_domains.add(f_domain)
                            if f_domain.startswith("www."):
                                allowed_domains.add(f_domain[4:])
                            else:
                                allowed_domains.add("www." + f_domain)

                # WAF / Cloudflare challenge handling (DEF-NET-08)
                headers_lower = {k.lower(): v.lower() for k, v in (resp_headers or {}).items()}
                cf_mitigated = headers_lower.get("cf-mitigated") == "challenge"
                is_cf_server = "cloudflare" in headers_lower.get("server", "")
                html_lower = html.lower() if html else ""
                has_cf_body_sig = any(sig in html_lower for sig in [
                    "cf-turnstile",
                    "challenge-platform",
                    "cf-challenge",
                    "just a moment...",
                    "attention required! | cloudflare",
                    "please wait while we verify you are human",
                    "enable javascript and cookies to continue",
                    "security check to access"
                ])

                if (status_code == 429) or (status_code in (403, 503) and (cf_mitigated or is_cf_server or has_cf_body_sig)):
                    is_waf_challenge = True
                    retry_after = headers_lower.get("retry-after", "")
                    backoff_delay = 1.0
                    if retry_after:
                        try:
                            backoff_delay = float(retry_after)
                        except ValueError:
                            backoff_delay = 2.0
                    backoff_delay = min(max(backoff_delay, 0.1), 5.0)
                    _stop_event.wait(timeout=backoff_delay)

                # If this was a redirect hop and destination is internal: enqueue destination into BFS queue
                if is_redirect and final_url and final_url != url:
                    f_p = urlparse(final_url)
                    f_origin = f"{f_p.scheme.lower()}://{f_p.netloc.lower()}"
                    f_domain = f_p.netloc.lower()
                    norm_final = _normalize_url(final_url)
                    path_with_query = f_p.path + (("?" + f_p.query) if f_p.query else "")
                    with lock:
                        is_same_host = (f_origin in allowed_origins or f_domain in allowed_domains)
                        if (is_same_host
                                and norm_final not in visited
                                and is_allowed(path_with_query)
                                and len(visited) < max_pages):
                            visited.add(norm_final)
                            bfs_queue.put((norm_final, depth))

                # Extract links for BFS:
                # Do NOT extract links from WAF challenge pages, errors, or redirect hops (DEF-NET-08)
                _crawl_soup = None  # will be set below if we parse HTML for link extraction
                if is_html and depth < max_depth and not _stop_event.is_set() and not is_waf_challenge and status_code < 400 and not is_redirect:
                    _crawl_soup = BeautifulSoup(html, "html.parser")
                    base_tag = _crawl_soup.find("base", href=True)
                    page_nofollow = False
                    robots_tag = _crawl_soup.find(
                        "meta", attrs={"name": re.compile(r"^robots$", re.I)})
                    if robots_tag and "nofollow" in (robots_tag.get("content") or "").lower():
                        page_nofollow = True
                    doc_url = final_url or url
                    if base_tag and base_tag.get("href"):
                        base_url = urljoin(doc_url, base_tag["href"].strip())
                    else:
                        base_url = doc_url

                    for a in _crawl_soup.find_all("a", href=True):
                        href = a["href"].strip()
                        if not href or href.startswith("#"):
                            continue
                        lower_href = href.lower()
                        if any(lower_href.startswith(p) for p in [
                            "javascript:", "mailto:", "tel:", "sms:", "data:",
                            "callto:", "whatsapp:", "skype:", "blob:", "ftp:"
                        ]):
                            continue
                        if _CRAWL_RESPECT_NOFOLLOW or page_nofollow:
                            rel = a.get("rel") or []
                            if isinstance(rel, str):
                                rel = [rel]
                            if any(str(r).lower() == "nofollow" for r in rel):
                                continue
                        try:
                            resolved = urljoin(base_url, href)
                            normalized = _normalize_url(resolved)
                            p = urlparse(normalized)
                            if p.scheme not in ("http", "https"):
                                continue

                            p_origin = f"{p.scheme.lower()}://{p.netloc.lower()}"
                            p_domain = p.netloc.lower()
                            path_with_query = p.path + (("?" + p.query) if p.query else "")

                            with lock:
                                is_same_host = (p_origin in allowed_origins or p_domain in allowed_domains)
                                if (is_same_host
                                        and normalized not in visited
                                        and is_allowed(path_with_query)
                                        and len(visited) < max_pages):
                                    visited.add(normalized)
                                    bfs_queue.put((normalized, depth + 1))
                        except Exception:
                            pass
            finally:
                if hasattr(resp, 'close'):
                    resp.close()
        except (TooManyRedirects, CurlError) as e:
            _crawl_soup = None
            is_redirect_loop = (
                isinstance(e, TooManyRedirects)
                or getattr(e, "code", None) == 47
                or "redirect" in str(e).lower()
            )
            resp = getattr(e, "response", None)
            if is_redirect_loop:
                status_code = 310
            elif resp:
                status_code = resp.status_code
                if getattr(resp, "history", None):
                    is_redirect = True
                    status_code = resp.history[0].status_code
                    redir_target = resp.history[0].headers.get("Location")
                    final_url = urljoin(url, redir_target) if redir_target else (resp.url or url)
                    if len(resp.history) > 1:
                        chain_str = " -> ".join([f"[{h.status_code}] {h.url}" for h in resp.history]) + f" -> [{resp.status_code}] {resp.url}"
                        row_issues.append(f"[Warning] Redirect chain ({len(resp.history)} hops): {chain_str}")
                    for hop in resp.history:
                        if hop.status_code in (302, 307):
                            row_issues.append("[Notice] Temporary Redirect")
                            break
                else:
                    redir_target = resp.headers.get("Location")
                    if redir_target:
                        is_redirect = True
                        final_url = urljoin(url, redir_target)
                    else:
                        final_url = resp.url or url
            else:
                status_code = 0
                error_text = f"{type(e).__name__}: {e}"[:200]
            total_elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            response_time_ms = round(total_elapsed_ms, 2)
        except RequestException as e:
            _crawl_soup = None
            resp = getattr(e, "response", None)
            if resp:
                status_code = resp.status_code
                if getattr(resp, "history", None):
                    is_redirect = True
                    status_code = resp.history[0].status_code
                    redir_target = resp.history[0].headers.get("Location")
                    final_url = urljoin(url, redir_target) if redir_target else (resp.url or url)
                    if len(resp.history) > 1:
                        chain_str = " -> ".join([f"[{h.status_code}] {h.url}" for h in resp.history]) + f" -> [{resp.status_code}] {resp.url}"
                        row_issues.append(f"[Warning] Redirect chain ({len(resp.history)} hops): {chain_str}")
                    for hop in resp.history:
                        if hop.status_code in (302, 307):
                            row_issues.append("[Notice] Temporary Redirect")
                            break
                else:
                    redir_target = resp.headers.get("Location")
                    if redir_target:
                        is_redirect = True
                        final_url = urljoin(url, redir_target)
                    else:
                        final_url = resp.url or url
            else:
                status_code = 0
                error_text = f"{type(e).__name__}: {e}"[:200]
            total_elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            response_time_ms = round(total_elapsed_ms, 2)
        except Exception as e:
            _crawl_soup = None
            resp = getattr(e, "response", None)
            if resp:
                status_code = resp.status_code
                if getattr(resp, "history", None):
                    is_redirect = True
                    status_code = resp.history[0].status_code
                    redir_target = resp.history[0].headers.get("Location")
                    final_url = urljoin(url, redir_target) if redir_target else (resp.url or url)
                    if len(resp.history) > 1:
                        chain_str = " -> ".join([f"[{h.status_code}] {h.url}" for h in resp.history]) + f" -> [{resp.status_code}] {resp.url}"
                        row_issues.append(f"[Warning] Redirect chain ({len(resp.history)} hops): {chain_str}")
                    for hop in resp.history:
                        if hop.status_code in (302, 307):
                            row_issues.append("[Notice] Temporary Redirect")
                            break
                else:
                    redir_target = resp.headers.get("Location")
                    if redir_target:
                        is_redirect = True
                        final_url = urljoin(url, redir_target)
                    else:
                        final_url = resp.url or url
            else:
                status_code = 0
                error_text = f"{type(e).__name__}: {e}"[:200]
            total_elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            response_time_ms = round(total_elapsed_ms, 2)

        if _stop_event.is_set():
            return

        # Audit page — reuse pre-parsed soup if available (PERF-CRAWL-01: avoid double HTML parse)
        row = audit_page(
            url,
            status_code,
            html,
            final_url if _normalize_url(str(final_url)) != _normalize_url(str(url)) else "",
            headers=resp_headers if status_code else None,
            ttfb_ms=ttfb_ms,
            response_time_ms=response_time_ms,
            soup=_crawl_soup,
        )
        row["depth"] = depth

        # A bare "HTTP 0" told the user nothing about why the page failed.
        if status_code == 0 and error_text:
            row["issues"] = f"{row.get('issues') or '[Error] HTTP 0'} — {error_text}"

        if row_issues:
            existing = row.get("issues", "")
            row["issues"] = "; ".join(p for p in [existing] + row_issues if p)
            row["issue_count"] = row.get("issue_count", 0) + len(row_issues)



        if (not is_html_resp and not is_redirect and 200 <= status_code < 300
                and not html and row.get("title_issue") == "Empty page"):
            # PDFs, images, feeds etc. are valid resources, not empty HTML pages
            row["title_issue"] = ""
            row["is_indexable"] = "noindex" not in str(row.get("x_robots_tag", "") or "").lower()
            row["issues"] = f"[Notice] Non-HTML resource ({content_type_seen or 'unknown type'})"
            row["issue_count"] = 1

        if is_redirect:
            row["status_code"] = status_code
            row["redirect_url"] = final_url
            row["title"] = ""

        if is_redirect_loop:
            row["status_code"] = 310
            row["issues"] = "[Error] Circular redirect detected"
            row["title_issue"] = "Circular redirect detected"
            row["issue_count"] = max(row.get("issue_count", 0), 1)

        if is_waf_challenge:
            row["issues"] = f"[Error] WAF / Bot Challenge Detected (HTTP {status_code})"
            row["title_issue"] = "WAF Challenge Detected"
            row["issue_count"] = max(row.get("issue_count", 0), 1)

        with lock:
            crawled_count += 1
            current_crawled = crawled_count
            current_queued = bfs_queue.qsize()

        # Send to Database
        if db_engine:
            db_engine.queue_record(row)

        # Send lightweight event to UI
        if ui_queue:
            ui_queue.put({
                "type": "PAGE_AUDITED",
                "url": url,
                "status_code": status_code,
                "issue_count": row.get("issue_count", 0),
                "title": row.get("title"),
                "meta_description": row.get("meta_description"),
                "images_without_alt": row.get("images_without_alt", 0),
                "redirect_url": row.get("redirect_url"),
                "is_indexable": row.get("is_indexable", True),
                "heading_issue": row.get("heading_issue"),
                "title_issue": row.get("title_issue"),
                "meta_description_issue": row.get("meta_description_issue"),
                "issues": row.get("issues", ""),
                "crawled": current_crawled,
                "queued": current_queued
            })

    try:
        # ThreadPool execution
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = set()

            while not _stop_event.is_set():
                while _pause_event.is_set() and not _stop_event.is_set():
                    time.sleep(0.5)

                while len(futures) < concurrency and not bfs_queue.empty():
                    if crawled_count + len(futures) >= max_pages:
                        break
                    url, depth = bfs_queue.get()
                    futures.add(executor.submit(fetch_page, url, depth))

                if not futures:
                    break

                done, not_done = concurrent.futures.wait(futures, timeout=0.1, return_when=concurrent.futures.FIRST_COMPLETED)
                for f in done:
                    try:
                        f.result()
                    except Exception as e:
                        logger.error(f"THREAD ERROR: {e}", exc_info=True)
                futures = not_done

            # Each Playwright browser belongs to the worker thread that created it,
            # so shut the browsers down from inside the workers before the pool exits.
            if settings and settings.get("js_rendering") and _pw_instances:
                n_workers = len(getattr(executor, "_threads", ())) or 1
                barrier = threading.Barrier(n_workers)

                def _cleanup_job():
                    try:
                        barrier.wait(timeout=5)
                    except threading.BrokenBarrierError:
                        pass
                    _close_thread_playwright()

                for fut in [executor.submit(_cleanup_job) for _ in range(n_workers)]:
                    try:
                        fut.result(timeout=15)
                    except Exception:
                        pass
    finally:
        cleanup_playwright()
        session.close()
        fallback_session.close()
        plain_session.close()
        if db_engine:
            db_engine.stop_and_flush()
        on_done(crawled_count, _stop_event.is_set())
