"""
health_score.py — Boost It Junior Site Health Score Calculator

Computes a single 0-100 score from crawl statistics.

The score is **prevalence based**: each issue family contributes a penalty
proportional to the share of scored pages it affects, weighted by how much
that family matters for SEO. Absolute counts are deliberately *not* used,
because they make the score depend on how big the crawl limit was rather than
on how healthy the site is.

    score = 100 * (1 - SUM(weight_i * affected_i / scored_pages))

"Scored pages" are pages that loaded as HTML plus broken pages (4xx/5xx or no
response); redirects and non-HTML files are excluded. Callers must count
`affected_i` over that same population (see MainWindow._score_inputs), or a
family's share can exceed 100% and be silently clamped.

With weights summing to 1.0, a site where every page carries every defect
scores 0, a clean site scores 100, and the same *per-page* defect rate scores
the same on a 50-page site and an 8,000-page site.
"""

from __future__ import annotations

# ── Weights (must sum to 1.0) ────────────────────────────────────────────────
_W_ERRORS = 0.45    # Pages with errors: broken (4xx/5xx, no response) or an on-page [Error]
_W_WARNINGS = 0.25  # Title length, missing meta desc, duplicate H1, etc.
_W_NOINDEX = 0.20   # Indexable-looking pages blocked by a noindex directive
_W_NO_ALT = 0.10    # Images missing alt text (accessibility + SEO)

_FAMILY_LABELS = {
    "errors": "Pages with errors",
    "warnings": "On-page warnings",
    "noindex": "Noindex directives",
    "no_alt": "Images missing alt text",
}


def _rate(affected: int, total: int) -> float:
    """Share of pages affected, clamped to 0..1."""
    if total <= 0:
        return 0.0
    return max(0.0, min(1.0, float(affected or 0) / float(total)))


def score_breakdown(
    errors: int,
    warnings: int,
    noindex_count: int,
    no_alt: int,
    total_pages: int,
    no_alt_pages: int | None = None,
) -> list[tuple[str, float, float]]:
    """Return [(family_key, points_lost, rate)] sorted by points lost, worst first.

    `no_alt` is an image count, not a page count, so callers should pass
    `no_alt_pages` — the number of pages that contain at least one image
    without alt text. When it is omitted the image bucket is skipped rather
    than silently scoring image count against page count.
    """
    total = max(int(total_pages or 0), 0)
    if total == 0:
        return []

    buckets: list[tuple[str, float, int | None]] = [
        ("errors", _W_ERRORS, errors),
        ("warnings", _W_WARNINGS, warnings),
        ("noindex", _W_NOINDEX, noindex_count),
        ("no_alt", _W_NO_ALT, no_alt_pages),
    ]

    out: list[tuple[str, float, float]] = []
    for key, weight, affected in buckets:
        if affected is None:
            continue
        rate = _rate(affected, total)
        out.append((key, weight * rate * 100.0, rate))
    out.sort(key=lambda row: row[1], reverse=True)
    return out


def compute_health_score(
    errors: int,
    warnings: int,
    noindex_count: int,
    no_alt: int,
    total_pages: int,
    no_alt_pages: int | None = None,
) -> tuple[int, str, str]:
    """
    Compute a 0–100 site health score.

    Args:
        errors:       pages with at least one [Error] (or a 4xx/5xx/0 status)
        warnings:     pages with at least one [Warning]
        noindex_count: 2xx pages carrying a noindex directive
        no_alt:       images missing alt text (kept for API compatibility)
        total_pages:  indexable 2xx pages in the crawl (the denominator)
        no_alt_pages: pages containing >= 1 image without alt text

    Returns:
        (score, grade_label, hex_color)
        e.g. (74, "Needs Work", "#F59E0B")
    """
    total = max(int(total_pages or 0), 0)
    if total == 0:
        return 0, "No Data", "#71717A"

    breakdown = score_breakdown(
        errors=errors,
        warnings=warnings,
        noindex_count=noindex_count,
        no_alt=no_alt,
        total_pages=total,
        no_alt_pages=no_alt_pages,
    )

    lost = sum(points for _key, points, _rate in breakdown)
    score = max(0, min(100, int(round(100.0 - lost))))

    if score >= 80:
        grade = "Good"
        color = "#22C55E"   # green-500
    elif score >= 50:
        grade = "Needs Work"
        color = "#F59E0B"   # amber-500
    else:
        grade = "Critical"
        color = "#EF4444"   # red-500

    return score, grade, color


def score_label(score: int, grade: str) -> str:
    """Return a short display string, e.g. '74 / 100  Needs Work'."""
    return f"{score}/100  {grade}"


def top_families(
    errors: int,
    warnings: int,
    noindex_count: int,
    no_alt: int,
    total_pages: int,
    no_alt_pages: int | None = None,
    limit: int = 2,
) -> list[str]:
    """Human-readable names of the biggest score contributors, worst first."""
    rows = score_breakdown(errors, warnings, noindex_count, no_alt,
                           total_pages, no_alt_pages=no_alt_pages)
    names = []
    for key, points, rate in rows:
        if points < 0.5:
            continue
        names.append(f"{_FAMILY_LABELS[key]} ({rate * 100:.0f}% of pages)")
        if len(names) >= limit:
            break
    return names
