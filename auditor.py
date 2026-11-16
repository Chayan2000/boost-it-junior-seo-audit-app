# auditor.py - Per-page SEO checks for Boost It Local
# Returns a dict representing one row of audit data.

import re
import json as _json
import threading
import hashlib
from urllib.parse import urlparse, urljoin
from curl_cffi import requests
from bs4 import BeautifulSoup

_IMAGE_CACHE_LOCK = threading.Lock()
IMAGE_SIZE_CACHE = {}
MAX_IMAGE_CACHE_SIZE = 5000

# Image byte sizes used to cost one blocking HEAD request per image, per page,
# from inside the crawl worker (a new ThreadPoolExecutor per page). That made
# the crawler 2-10x slower than it needed to be and fired HEADs at third-party
# CDNs the user does not own. Measurement is now opt-in; when it is off the
# "Large (>200KB)" rule simply never fires instead of stalling the crawl.
FETCH_IMAGE_SIZES = False

_HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)

# Elements whose contents are never rendered, so they must not count towards
# headings or word count (a <template> H1 was producing false "Multiple H1s").
# "head" is deliberately absent: BeautifulSoup nests the whole body inside an
# unclosed <head> on malformed pages, which would hide every heading.
_HIDDEN_TAGS = {"template", "noscript", "svg", "script", "style"}

_PLACEHOLDER_SRC = re.compile(r"(spacer|blank|placeholder|pixel|transparent|1x1)[^/]*\.(gif|png|svg|webp)$", re.I)


def _is_hidden(el) -> bool:
    """True when the element is inside a non-rendered container."""
    try:
        node = el
        while node is not None:
            name = getattr(node, "name", None)
            if name in _HIDDEN_TAGS:
                return True
            if getattr(node, "attrs", None):
                if "hidden" in node.attrs:
                    return True
                style = node.get("style") or ""
                if style and _HIDDEN_STYLE.search(style):
                    return True
            node = node.parent
    except Exception:
        pass
    return False


def _srcset_first(value: str) -> str:
    """First candidate URL out of a srcset attribute."""
    for part in str(value or "").split(","):
        url = part.strip().split(" ")[0].strip()
        if url:
            return url
    return ""


def _resolve_image_src(img, page_url: str) -> str:
    """Real image URL for an <img>, including lazy-load and srcset patterns.

    Only reading img["src"] meant every lazy-loaded / <picture> / srcset image
    was invisible to the alt-text audit — i.e. most of a WordPress or Shopify
    catalogue.
    """
    src = (img.get("src") or "").strip()
    is_placeholder = (
        src.lower().startswith("data:")
        or (_PLACEHOLDER_SRC.search(src) is not None and len(src) < 200)
    )
    if src and not is_placeholder:
        return urljoin(page_url, src)

    for attr in ("data-src", "data-lazy", "data-lazy-src", "data-original",
                 "data-url", "data-image", "data-echo"):
        val = (img.get(attr) or "").strip()
        if val and not val.lower().startswith("data:"):
            return urljoin(page_url, val)

    for attr in ("srcset", "data-srcset"):
        first = _srcset_first(img.get(attr) or "")
        if first and not first.lower().startswith("data:"):
            return urljoin(page_url, first)
    return ""


def _get_cached_image_size(url: str):
    with _IMAGE_CACHE_LOCK:
        return IMAGE_SIZE_CACHE.get(url)


def _set_cached_image_size(url: str, size: int):
    with _IMAGE_CACHE_LOCK:
        if len(IMAGE_SIZE_CACHE) >= MAX_IMAGE_CACHE_SIZE:
            keys = list(IMAGE_SIZE_CACHE.keys())[: MAX_IMAGE_CACHE_SIZE // 2]
            for k in keys:
                del IMAGE_SIZE_CACHE[k]
        IMAGE_SIZE_CACHE[url] = size


def _probe_image_sizes(urls) -> None:
    """Opt-in image byte-size lookup (only when FETCH_IMAGE_SIZES is enabled).

    Bounded to 5 concurrent HEADs and a 3s timeout, and skipped for anything
    already cached. Never called by default.
    """
    import concurrent.futures

    pending = [u for u in set(urls) if u and u.startswith("http") and _get_cached_image_size(u) is None]
    if not pending:
        return

    def _one(img_url):
        try:
            import requests as _pyrequests
            r = _pyrequests.head(img_url, timeout=3, allow_redirects=True)
            _set_cached_image_size(img_url, int(r.headers.get("Content-Length", 0) or 0))
        except Exception:
            _set_cached_image_size(img_url, 0)

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            list(executor.map(_one, pending))
    except Exception:
        pass


def _extract_schema_types(data) -> list:
    types = []
    if isinstance(data, list):
        for item in data:
            types.extend(_extract_schema_types(item))
    elif isinstance(data, dict):
        if "@type" in data:
            t = data["@type"]
            if isinstance(t, list):
                types.extend(str(x) for x in t if x)
            elif isinstance(t, str) and t.strip():
                types.append(t.strip())
        if "@graph" in data:
            types.extend(_extract_schema_types(data["@graph"]))
        if "mainEntity" in data:
            types.extend(_extract_schema_types(data["mainEntity"]))
    return types


def _strip_www(host: str) -> str:
    host = (host or "").lower()
    return host[4:] if host.startswith("www.") else host


def _same_site(host_a: str, host_b: str) -> bool:
    """True when both hosts are the same site, treating www./apex as equivalent
    and sub-domains as internal (matches the crawler's own www aliasing)."""
    a, b = _strip_www(host_a), _strip_www(host_b)
    return a == b or a.endswith("." + b)


def _canon_key(u: str) -> str:
    """Comparable form of a URL: lower-case scheme/host, drop fragment and default path."""
    try:
        p = urlparse(u.strip())
        path = p.path or "/"
        return f"{p.scheme.lower()}://{p.netloc.lower()}{path}{('?' + p.query) if p.query else ''}"
    except Exception:
        return u


def _page_group(url: str) -> str:
    """Coarse template/section bucket for a URL, e.g. '/' , '/about', '/product/'.

    Gives the Issues Dashboard and reports the same "this affects the product
    section" insight without a full template-clustering model.
    """
    try:
        path = urlparse(url).path or "/"
        parts = [p for p in path.split("/") if p]
        if not parts:
            return "/"
        if len(parts) == 1:
            return "/" + parts[0][:60]
        return "/" + parts[0][:60] + "/"
    except Exception:
        return "/"


def _content_hash(text: str) -> str:
    """Stable hash of normalised page text, used for duplicate-content groups."""
    try:
        norm = re.sub(r"\s+", " ", (text or "")).strip().lower()
        if not norm:
            return ""
        return hashlib.sha1(norm.encode("utf-8", "ignore")).hexdigest()[:16]
    except Exception:
        return ""


# ── Structured-data validation ───────────────────────────────────────────────
# Required properties per type, from Google's rich-result documentation and the
# schema.org "required" markers. Presence of a JSON-LD block was previously
# treated as valid regardless of its contents.
_SCHEMA_REQUIRED = {
    "Product": ["name", "image", "offers"],
    "Offer": ["price", "priceCurrency"],
    "AggregateOffer": ["lowPrice", "priceCurrency"],
    "Article": ["headline", "image", "datePublished"],
    "BlogPosting": ["headline", "image", "datePublished"],
    "NewsArticle": ["headline", "image", "datePublished"],
    "BreadcrumbList": ["itemListElement"],
    "FAQPage": ["mainEntity"],
    "Question": ["name", "acceptedAnswer"],
    "Organization": ["name", "url"],
    "WebSite": ["url", "name"],
    "Event": ["name", "startDate", "location"],
    "Recipe": ["name", "image", "recipeIngredient", "recipeInstructions"],
    "VideoObject": ["name", "thumbnailUrl", "uploadDate"],
    "Person": ["name"],
    "WebPage": ["name"],
}

_LOCAL_BIZ_EXTRA = ["telephone", "url", "openingHoursSpecification", "geo"]
_LOCAL_BIZ_TYPES = {
    "LocalBusiness", "Restaurant", "Store", "Dentist", "Physician", "LegalService",
    "HomeAndConstructionBusiness", "ProfessionalService", "BeautySalon",
    "HairSalon", "AutoRepair", "Hotel", "LodgingBusiness", "MedicalBusiness",
    "FinancialService", "RealEstateAgent", "TravelAgency", "Bakery", "CafeOrCoffeeShop",
}


def _iter_schema_nodes(data):
    """Yield (node_dict, type_name) for every typed node, including @graph."""
    if isinstance(data, list):
        for item in data:
            yield from _iter_schema_nodes(item)
    elif isinstance(data, dict):
        t = data.get("@type")
        names = t if isinstance(t, list) else ([t] if isinstance(t, str) else [])
        for name in names:
            if isinstance(name, str) and name.strip():
                yield data, name.strip()
        if "@graph" in data:
            yield from _iter_schema_nodes(data["@graph"])
        if "mainEntity" in data:
            yield from _iter_schema_nodes(data["mainEntity"])


def _has_value(node: dict, field: str) -> bool:
    if field not in node:
        return False
    v = node[field]
    if isinstance(v, (list, dict, tuple)):
        return len(v) > 0
    return v is not None and str(v).strip() != ""


def _schema_issues(data) -> list:
    """Validation issues for one parsed JSON-LD payload."""
    issues = []
    seen = set()
    for node, type_name in _iter_schema_nodes(data):
        key = (id(node), type_name)
        if key in seen:
            continue
        seen.add(key)

        is_local_biz = type_name in _LOCAL_BIZ_TYPES or type_name.endswith("Business")
        required = _SCHEMA_REQUIRED.get(type_name)
        if is_local_biz:
            required = ["name", "address"]

        if required:
            missing = [f for f in required if not _has_value(node, f)]
            if missing:
                issues.append(
                    f"[Warning] Schema {type_name} missing required field(s): {', '.join(missing)}")

        if is_local_biz:
            missing_extra = [f for f in _LOCAL_BIZ_EXTRA if not _has_value(node, f)]
            if missing_extra:
                issues.append(
                    f"[Notice] Schema {type_name} missing recommended field(s): {', '.join(missing_extra)}")
            addr = node.get("address")
            if isinstance(addr, dict):
                addr_missing = [f for f in ("streetAddress", "addressLocality", "postalCode", "addressCountry")
                                if not _has_value(addr, f)]
                if addr_missing:
                    issues.append(
                        f"[Warning] Schema {type_name} PostalAddress missing: {', '.join(addr_missing)}")

        if type_name in ("Product", "Offer", "AggregateOffer"):
            offers = node.get("offers")
            for offer in (offers if isinstance(offers, list) else [offers]):
                if isinstance(offer, dict) and not (
                        _has_value(offer, "price") or _has_value(offer, "priceSpecification")):
                    issues.append(f"[Warning] Schema {type_name} offer has no price")
                    break
    return issues


def audit_page(url: str, status_code: int, html: str, final_url: str = "", headers: dict = None, ttfb_ms: float = 0, response_time_ms: float = 0, soup=None) -> dict:
    """
    Parse the HTML and return a structured audit row dict.
    If html is empty (fetch failed), returns minimal error row.
    Accepts an optional pre-parsed BeautifulSoup `soup` object to avoid
    re-parsing HTML that was already parsed in the crawler (PERF-CRAWL-01).
    """
    row = {
        "url": url,
        "status_code": status_code,
        "redirect_url": final_url if final_url and final_url != url else "",
        # Meta
        "title": "",
        "title_length": 0,
        "title_issue": "",
        "meta_description": "",
        "meta_description_length": 0,
        "meta_description_issue": "",
        # Headings
        "h1_count": 0,
        "h1_text": "",
        "h2_count": 0,
        "h3_count": 0,
        "heading_issue": "",
        # Images
        "total_images": 0,
        "images_without_alt": 0,
        "image_issue": "",
        # Links
        "internal_links": 0,
        "external_links": 0,
        # Technical
        "canonical": "",
        "canonical_status": "Missing",
        "meta_robots": "",
        "lang": "",
        "is_indexable": True,
        # Open Graph
        "og_title": "",
        "og_description": "",
        "og_image": "",
        # Schema
        "has_schema": False,
        "schema_types": "",
        "content_hash": "",
        "page_group": _page_group(url),
        # Content
        "word_count": 0,
        # Issues
        "issue_count": 0,
        "issues": "",
        "ttfb_ms": ttfb_ms,
        "response_time_ms": response_time_ms,
        "compression": headers.get("Content-Encoding", "") if headers else "",
        "x_robots_tag": headers.get("X-Robots-Tag", "") if headers else "",
    }

    # HTTP error codes (4xx, 5xx, or connection failure 0)
    if status_code >= 400 or status_code == 0:
        row["is_indexable"] = False
        row["title_issue"] = "Page not accessible"
        row["issues"] = f"[Error] HTTP {status_code}"
        row["issue_count"] = 1
        return row

    # HTTP redirects (3xx) - not errors, not indexable
    if 300 <= status_code < 400:
        row["is_indexable"] = False
        row["title_issue"] = ""
        issues = []
        if row["redirect_url"]:
            issues.append(f"[Notice] Redirect -> {row['redirect_url']}")
        else:
            issues.append(f"[Notice] HTTP {status_code} Redirect")
        row["issues"] = "; ".join(issues)
        row["issue_count"] = len(issues)
        return row

    # Empty response body for other responses
    if not html:
        row["is_indexable"] = False
        row["title_issue"] = "Empty page"
        row["issues"] = "[Warning] Empty response body"
        row["issue_count"] = 1
        return row

    issues = []
    try:
        if soup is None:
            soup = BeautifulSoup(html, "html.parser")
    except Exception as e:
        row["issues"] = f"[Error] HTML Parser Error: {e}"
        row["issue_count"] = 1
        return row

    # ── Title ─────────────────────────────────────────────────────────────────
    # <title> elements inside inline <svg> describe the graphic, not the document
    title_tags = [t for t in soup.find_all("title") if t.find_parent("svg") is None]
    title_tag = title_tags[0] if title_tags else None
    title = title_tag.get_text(strip=True) if title_tag else ""
    row["title"] = title
    row["title_length"] = len(title)
    if not title:
        row["title_issue"] = "Missing"
        issues.append("[Error] Missing title")
    elif len(title) < 30:
        row["title_issue"] = f"Too short ({len(title)})"
        issues.append("[Warning] Title too short (<30)")
    elif len(title) > 60:
        row["title_issue"] = f"Too long ({len(title)})"
        issues.append("[Warning] Title too long (>60)")

    if len(title_tags) > 1:
        row["title_issue"] = f"Multiple titles ({len(title_tags)})"
        issues.append(f"[Error] Multiple title tags ({len(title_tags)})")

    # ── Meta Description ──────────────────────────────────────────────────────
    desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    desc = (desc_tag.get("content", "") or "").strip() if desc_tag else ""
    row["meta_description"] = desc
    row["meta_description_length"] = len(desc)
    if not desc:
        row["meta_description_issue"] = "Missing"
        issues.append("[Warning] Missing meta description")
    elif len(desc) < 70:
        row["meta_description_issue"] = f"Too short ({len(desc)})"
        issues.append("[Notice] Meta description too short (<70)")
    elif len(desc) > 160:
        row["meta_description_issue"] = f"Too long ({len(desc)})"
        issues.append("[Warning] Meta description too long (>160)")

    # ── Headings ──────────────────────────────────────────────────────────────
    # Only rendered headings count: <template>, [hidden] and display:none were
    # producing false "Multiple H1s" errors on ordinary WordPress themes.
    h1s = [h for h in soup.find_all("h1") if not _is_hidden(h)]
    row["h1_count"] = len(h1s)
    h1_texts = [h.get_text(strip=True) for h in h1s]
    row["h1_text"] = " | ".join(h1_texts)[:200]
    row["h2_count"] = len([h for h in soup.find_all("h2") if not _is_hidden(h)])
    row["h3_count"] = len([h for h in soup.find_all("h3") if not _is_hidden(h)])
    if len(h1s) == 0:
        row["heading_issue"] = "No H1"
        issues.append("[Warning] No H1 tag")
    elif not any(h1_texts):
        row["heading_issue"] = "Empty H1"
        issues.append("[Warning] Empty H1 tag")
    elif len(h1s) > 1:
        row["heading_issue"] = f"Multiple H1s ({len(h1s)})"
        issues.append(f"[Error] Multiple H1 tags ({len(h1s)})")

    # ── Images ────────────────────────────────────────────────────────────────
    images = soup.find_all("img")

    if FETCH_IMAGE_SIZES:
        _probe_image_sizes([_resolve_image_src(i, url) for i in images])

    row["total_images"] = len(images)
    image_assets = []
    missing_alt_urls = []
    lazy_images = 0
    no_dimension = 0
    for img in images:
        has_alt = img.has_attr("alt")
        alt = (img.get("alt") or "").strip()
        resolved_src = _resolve_image_src(img, url)

        if any((img.get(a) or "").strip() for a in ("data-src", "data-lazy", "data-lazy-src",
                                                    "data-original", "data-srcset")):
            lazy_images += 1

        if not resolved_src:
            # <img> with no resolvable source (JS-injected or empty) — still a
            # content image, so an absent alt attribute is still a finding.
            if not has_alt:
                missing_alt_urls.append(f"(no src) alt={alt!r}")
            continue

        cached = _get_cached_image_size(resolved_src)
        size_bytes = cached if cached is not None else 0

        size_str = ""
        if size_bytes > 0:
            kb = size_bytes / 1024
            size_str = f"{kb/1024:.1f} MB" if kb > 1024 else f"{kb:.1f} KB"

        issue = ""
        if not has_alt:
            issue = "Missing Alt"
            missing_alt_urls.append(resolved_src)
        elif size_bytes > 200 * 1024:
            issue = "Large (>200KB)"

        if not (img.get("width") and img.get("height")):
            no_dimension += 1

        image_assets.append({
            "url": resolved_src,
            "alt": alt,
            "size_bytes": size_bytes,
            "size_str": size_str,
            "issue": issue
        })
    row["image_assets"] = image_assets
    row["missing_alt_urls"] = ",\n".join(missing_alt_urls)
    row["lazy_images"] = lazy_images

    no_alt = len(missing_alt_urls)
    row["images_without_alt"] = no_alt
    if no_alt > 0:
        row["image_issue"] = f"{no_alt} missing alt"
        issues.append(f"[Warning] {no_alt} image(s) missing alt text")
    if no_dimension > 0:
        issues.append(f"[Notice] {no_dimension} image(s) missing width/height (layout shift risk)")

    # ── Links ─────────────────────────────────────────────────────────────────
    outlinks = []
    try:
        base_origin = urlparse(url).netloc.lower()
        internal = 0
        external = 0
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href.startswith("#") or href.lower().startswith(
                    ("javascript:", "mailto:", "tel:", "sms:", "data:", "callto:", "whatsapp:", "skype:", "blob:", "ftp:")):
                continue
            try:
                resolved = urljoin(url, href)
                parsed_link = urlparse(resolved)
                if parsed_link.scheme not in ("http", "https"):
                    continue
                resolved_netloc = parsed_link.netloc.lower()
                is_internal = _same_site(resolved_netloc, base_origin)
                if is_internal:
                    internal += 1
                else:
                    external += 1

                anchor = a.get_text(separator=" ", strip=True)
                rel_attr = a.get("rel", [])
                if isinstance(rel_attr, str):
                    rel_attr = [rel_attr]
                rel_attr = [r.lower() for r in rel_attr]
                rel_val = "nofollow" if "nofollow" in rel_attr else "dofollow"

                outlinks.append({
                    "url": resolved,
                    "anchor": anchor,
                    "rel": rel_val,
                    "is_internal": is_internal
                })
            except Exception:
                pass
        row["internal_links"] = internal
        row["external_links"] = external
    except Exception:
        pass

    # --- Hreflang Tags ---
    try:
        hreflangs = soup.find_all("link", rel="alternate", hreflang=True)
        for h in hreflangs:
            h_url = h.get("href", "").strip()
            h_lang = h.get("hreflang", "").strip()
            if h_url and h_lang:
                try:
                    resolved = urljoin(url, h_url)
                    h_p = urlparse(resolved)
                    h_internal = _same_site(h_p.netloc, base_origin)
                    outlinks.append({
                        "url": resolved,
                        "anchor": h_lang,
                        "rel": f"hreflang:{h_lang}",
                        "is_internal": h_internal
                    })
                except Exception:
                    pass
    except Exception:
        pass

    row["outlinks"] = outlinks

    # ── Technical SEO ─────────────────────────────────────────────────────────
    canon_tags = [
        link for link in soup.find_all("link")
        if "canonical" in [
            r.lower()
            for r in (
                link.get("rel")
                if isinstance(link.get("rel"), list)
                else [link.get("rel") or ""]
            )
        ]
    ]
    canon = canon_tags[0] if canon_tags else None
    canon_url = (canon.get("href", "") or "").strip() if canon else ""
    if canon_url:
        canon_resolved = urljoin(url, canon_url)
        row["canonical"] = canon_resolved
        if _canon_key(canon_resolved) == _canon_key(url) or (final_url and _canon_key(canon_resolved) == _canon_key(final_url)):
            row["canonical_status"] = "Self-Referencing"
        else:
            row["canonical_status"] = "Canonicalized"
            issues.append(f"[Notice] Canonicalized to {canon_resolved}")
    else:
        row["canonical"] = ""
        row["canonical_status"] = "Missing"
        issues.append("[Warning] Missing canonical tag")

    if len(canon_tags) > 1:
        row["canonical_status"] = "Multiple"
        issues.append(f"[Error] Multiple canonical tags ({len(canon_tags)})")

    robots_meta = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
    robots_content = (robots_meta.get("content", "") or "").lower() if robots_meta else ""
    row["meta_robots"] = robots_content
    x_robots = row["x_robots_tag"].lower()
    if "noindex" in robots_content or "noindex" in x_robots:
        row["is_indexable"] = False
        issues.append("[Notice] Page is noindex")
        # Contradictory directives: you cannot ask to be removed from the index
        # and simultaneously name a canonical version of yourself elsewhere.
        if row["canonical_status"] == "Canonicalized" and row["canonical"]:
            issues.append("[Warning] Conflicting signals: noindex combined with a canonical to another URL")

    html_tag = soup.find("html")
    row["lang"] = (html_tag.get("lang", "") or "") if html_tag else ""

    hreflangs = soup.find_all("link", rel="alternate")
    invalid_hreflangs = False
    relative_hreflangs = False
    hreflang_count = 0
    hreflang_codes = []
    has_xdefault = False
    for link in hreflangs:
        if link.get("hreflang"):
            hreflang_count += 1
            code = (link.get("hreflang") or "").strip().lower()
            hreflang_codes.append(code)
            if code == "x-default":
                has_xdefault = True
            href = link.get("href", "")
            if not href:
                invalid_hreflangs = True
            elif not href.startswith("http"):
                relative_hreflangs = True

    if invalid_hreflangs:
        issues.append("[Error] Invalid hreflang tags (missing href)")
    if relative_hreflangs:
        issues.append("[Error] Hreflang tags must use absolute URLs")
    if hreflang_count > 0:
        if not has_xdefault:
            issues.append("[Notice] hreflang set has no x-default entry")
        for code in hreflang_codes:
            if code == "x-default":
                continue
            if not re.match(r"^[a-z]{2,3}(-[a-z0-9]{2,8})*$", code) or len(code.split("-")[0]) not in (2, 3):
                issues.append(f"[Error] Invalid hreflang code '{code}'")
                break
        issues.append(f"[Notice] Contains {hreflang_count} hreflang tags")

    # ── Page quality / mobile / protocol checks ───────────────────────────────
    viewport = soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
    viewport_content = (viewport.get("content", "") or "").strip() if viewport else ""
    row["viewport"] = viewport_content
    if not viewport_content:
        issues.append("[Warning] Missing viewport meta tag (mobile usability)")
    elif "width=device-width" not in viewport_content.lower():
        issues.append("[Notice] Viewport meta does not use width=device-width")

    if title and h1_texts:
        norm_t = re.sub(r"\s+", " ", title).strip().lower()
        norm_h = re.sub(r"\s+", " ", h1_texts[0]).strip().lower()
        if norm_t and norm_t == norm_h:
            issues.append("[Notice] Title and H1 are identical")
    if title and desc:
        norm_t = re.sub(r"\s+", " ", title).strip().lower()
        norm_d = re.sub(r"\s+", " ", desc).strip().lower()
        if norm_t and norm_t == norm_d:
            issues.append("[Notice] Title and meta description are identical")

    try:
        levels = [int(h.name[1]) for h in soup.find_all(re.compile(r"^h[1-6]$"))
                  if not _is_hidden(h)]
        for prev, cur in zip(levels, levels[1:]):
            if cur - prev > 1:
                issues.append("[Notice] Heading levels skipped (e.g. H1 straight to H3)")
                break
    except Exception:
        pass

    if url.lower().startswith("https://"):
        insecure = 0
        for tag_name, attr in (("img", "src"), ("script", "src"), ("iframe", "src"),
                               ("link", "href"), ("source", "srcset"), ("form", "action")):
            for el in soup.find_all(tag_name):
                val = (el.get(attr) or "").strip()
                if val.lower().startswith("http://"):
                    insecure += 1
        if insecure:
            issues.append(f"[Warning] {insecure} insecure http:// subresource(s) on an HTTPS page")

    if status_code == 200:
        headline = f"{title} {row.get('h1_text', '')}".lower()
        if re.search(r"(page\s+not\s+found|404\s*(error|not\s*found)|nothing\s+found|"
                     r"page\s+(does\s+not|doesn't)\s+exist|no\s+longer\s+available)", headline):
            issues.append("[Warning] Possible soft 404 (error wording served with HTTP 200)")

    # ── Open Graph ────────────────────────────────────────────────────────────
    def og(prop):
        tag = soup.find("meta", property=prop)
        return (tag.get("content", "") or "").strip() if tag else ""

    row["og_title"] = og("og:title")
    row["og_description"] = og("og:description")
    row["og_image"] = og("og:image")

    # ── Schema.org ────────────────────────────────────────────────────────────
    schema_scripts = soup.find_all("script", type="application/ld+json")
    found_types = []
    has_valid_schema = False
    invalid_jsonld = 0
    for sc in schema_scripts:
        text = sc.get_text().strip()
        if text:
            try:
                data = _json.loads(text)
                has_valid_schema = True
                found_types.extend(_extract_schema_types(data))
                for problem in _schema_issues(data):
                    if problem not in issues:
                        issues.append(problem)
            except Exception:
                invalid_jsonld += 1
    if invalid_jsonld:
        issues.append(f"[Warning] Invalid JSON-LD ({invalid_jsonld} block(s) could not be parsed)")

    # Microdata extraction
    for elem in soup.find_all(attrs={"itemtype": True}):
        itemtype = elem.get("itemtype", "")
        if "schema.org" in itemtype.lower():
            t = itemtype.split("/")[-1].strip()
            if t:
                has_valid_schema = True
                found_types.append(t)
    
    # RDFa extraction
    for elem in soup.find_all(attrs={"typeof": True}):
        typeof = elem.get("typeof", "")
        if "schema:" in typeof.lower() or "schema.org" in typeof.lower():
            t = typeof.split(":")[-1].split("/")[-1].strip()
            if t:
                has_valid_schema = True
                found_types.append(t)

    if has_valid_schema or found_types:
        row["has_schema"] = True
    deduped = []
    for t in found_types:
        if t and t not in deduped:
            deduped.append(t)
    row["schema_types"] = ", ".join(deduped)

    # ── Word Count ────────────────────────────────────────────────────────────
    body = soup.find("body") or soup
    # Remove non-content and non-rendered tags before calculating word count
    for tag in body.find_all(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()
    for tag in body.find_all(style=_HIDDEN_STYLE):
        tag.decompose()
    for tag in body.find_all(attrs={"hidden": True}):
        tag.decompose()
    text = body.get_text(separator=" ")
    words = [w for w in text.split() if any(c.isalnum() for c in w)]
    row["word_count"] = len(words)
    # Only pages with real text get a content hash: hashing empty shells would
    # flag every blank template as duplicate content.
    row["content_hash"] = _content_hash(text) if len(words) >= 20 else ""
    if len(words) < 300:
        issues.append("[Notice] Low word count (<300)")

    # ── Redirect ──────────────────────────────────────────────────────────────
    if row["redirect_url"]:
        row["is_indexable"] = False
        issues.append(f"[Notice] Redirect -> {row['redirect_url']}")

    row["issue_count"] = len(issues)
    row["issues"] = "; ".join(issues)
    return row


CSV_FIELDS = [
    "url", "status_code", "redirect_url",
    "title", "title_length", "title_issue",
    "meta_description", "meta_description_length", "meta_description_issue",
    "h1_count", "h1_text", "h2_count", "h3_count", "heading_issue",
    "total_images", "images_without_alt", "image_issue", "missing_alt_urls",
    "internal_links", "external_links",
    "canonical", "canonical_status", "meta_robots", "lang", "is_indexable",
    "og_title", "og_description", "og_image",
    "has_schema", "schema_types",
    "word_count", "issue_count", "issues",
]
