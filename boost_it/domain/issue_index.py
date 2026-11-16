"""issue_index.py — one parser for the `pages.issues` string.

The crawl stores issues as a single `; `-joined string with a severity tag per
part ("[Error] Missing title; [Notice] Low word count (<300)"). Several places
used to parse that string independently (dashboard controller, HTML report,
issue index), which is how they drifted apart. Everything now goes through
here.

`parse_issues` returns one dict per issue occurrence:
    {"severity": "Error", "title": "Missing title", "detail": ""}
"""

from __future__ import annotations

import re

_SEVERITY_RE = re.compile(r"^\[(Error|Warning|Notice|Orphan)\]\s*", re.I)
_TAG_RE = re.compile(r"^\[[A-Za-z ]+\]\s*")
_COUNT_RE = re.compile(r"^\d+\s+")

# Issue titles that embed a per-URL / per-count value and must be collapsed so
# they group into one row.
_NORMALISERS = (
    (re.compile(r"^(\d+\s+)?image\(s\) missing alt text$", re.I), "Images missing alt text"),
    (re.compile(r"^(\d+\s+)?image\(s\) missing width/height.*$", re.I), "Images missing width/height"),
    (re.compile(r"^(\d+\s+)?insecure http:// subresource.*$", re.I), "Insecure http:// subresources"),
    (re.compile(r"^redirect chain.*$", re.I), "Redirect chain"),
    (re.compile(r"^redirect\s*->.*$", re.I), "Redirect"),
    (re.compile(r"^canonicalized to .*$", re.I), "Canonicalized to a different URL"),
    (re.compile(r"^invalid hreflang code .*$", re.I), "Invalid hreflang code"),
    (re.compile(r"^http 0\b.*$", re.I), "HTTP 0 (connection failed)"),
    (re.compile(r"^contains \d+ hreflang tags$", re.I), "Contains hreflang tags"),
    (re.compile(r"^redirect -> .*$", re.I), "Redirect"),
)

_SEVERITY_FOR_TAG = {"error": "Error", "warning": "Warning", "notice": "Notice", "orphan": "Warning"}


def normalize_issue_title(title: str) -> str:
    """Collapse per-URL/per-count detail so equal issues group together."""
    t = (title or "").strip()
    for pattern, replacement in _NORMALISERS:
        if pattern.match(t):
            return replacement
    return t


def parse_issues(issues: str) -> list[dict]:
    """Split a `pages.issues` string into individual issue occurrences."""
    out: list[dict] = []
    if not issues:
        return out
    seen = set()
    for part in str(issues).split("; "):
        part = part.strip()
        if not part:
            continue
        severity = "Notice"
        m = _SEVERITY_RE.match(part)
        if m:
            severity = _SEVERITY_FOR_TAG.get(m.group(1).lower(), "Notice")
        elif part.lower().startswith("[orphan]"):
            severity = "Warning"

        body = _TAG_RE.sub("", part).strip()
        if not body:
            continue

        detail = ""
        dm = re.search(r"\s*(\([^)]*\))$", body)
        if dm:
            detail = dm.group(1)
            body = body[: dm.start()].strip()

        title = normalize_issue_title(body)
        key = (severity, title)
        if key in seen:
            continue
        seen.add(key)
        out.append({"severity": severity, "title": title, "detail": detail})
    return out
