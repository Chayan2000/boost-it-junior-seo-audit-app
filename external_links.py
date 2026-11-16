"""external_links.py — optional outbound link checker.

The crawl has always stored external link edges but nothing ever read them, so
"broken outbound link" was invisible. This resolves the unique external targets
once (deduplicated, capped) and records their status, which then makes the
External Links tab and the per-page "[Warning] Broken external link" flag work.

Opt-in: it makes network requests to sites the user does not control.
"""

from __future__ import annotations

import concurrent.futures
import threading
import time

import logging

from curl_cffi import requests as cffi_requests

logger = logging.getLogger(__name__)


def _check_one(url: str, timeout: int, verify: bool, headers: dict):
    """Return (url, status_code, error). HEAD first, GET if HEAD is refused."""
    for method in ("head", "get"):
        try:
            fn = getattr(cffi_requests, method)
            resp = fn(url, timeout=timeout, allow_redirects=True, verify=verify, headers=headers)
            status = int(getattr(resp, "status_code", 0) or 0)
            try:
                resp.close()
            except Exception:
                pass
            if method == "head" and status in (403, 405, 501):
                continue  # server refuses HEAD specifically
            return url, status, ""
        except Exception as exc:
            last = f"{type(exc).__name__}: {exc}"[:200]
            if method == "head":
                continue
            return url, 0, last
    return url, 0, "HEAD/GET both failed"


def check_external_links(db_engine, limit: int = 500, workers: int = 8,
                         timeout: int = 10, verify: bool = True,
                         user_agent: str = None, deadline_seconds: int = 120) -> dict:
    """Resolve unique external link targets and store their status.

    Bounded by a wall-clock deadline so a crawl full of dead outbound hosts
    cannot make "finalising results" appear to hang.

    Returns {"checked": n, "broken": n, "total": n}.
    """
    stats = {"checked": 0, "broken": 0, "total": 0, "timed_out": False}
    if db_engine is None:
        return stats

    try:
        conn = db_engine.get_connection()
        rows = conn.execute(
            "SELECT DISTINCT target_url FROM link_edges "
            "WHERE is_internal = FALSE AND COALESCE(rel, '') NOT LIKE 'hreflang:%'"
        ).fetchall()
    except Exception as exc:
        logger.error("external link query failed: %s", exc)
        return stats

    urls = [r[0] for r in rows
            if isinstance(r[0], str) and r[0].lower().startswith(("http://", "https://"))]
    stats["total"] = len(urls)
    urls = urls[:max(1, int(limit))]
    if not urls:
        return stats

    headers = {"User-Agent": user_agent or "Mozilla/5.0"}
    # Outbound checking is a bonus pass, not the audit: keep it snappy and
    # abandon the rest once the deadline is hit.
    per_request_timeout = max(1, min(int(timeout or 10), 5))
    deadline = time.time() + max(5, int(deadline_seconds))
    lock = threading.Lock()
    results = []

    def _work(u):
        if time.time() > deadline:
            with lock:
                stats["timed_out"] = True
            return
        res = _check_one(u, per_request_timeout, verify, headers)
        with lock:
            results.append(res)
            stats["checked"] += 1
            if res[1] >= 400 or res[1] == 0:
                stats["broken"] += 1

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            list(pool.map(_work, urls))
    except Exception as exc:
        logger.error("external link check failed: %s", exc)
        return stats

    try:
        with db_engine._write_lock:
            cur = db_engine._writer_conn.cursor()
            cur.execute("DELETE FROM external_links")
            if results:
                cur.executemany(
                    "INSERT INTO external_links (url, status_code, error) VALUES (?, ?, ?)",
                    [(u, s, e) for u, s, e in results],
                )
            cur.close()
    except Exception as exc:
        logger.error("storing external link results failed: %s", exc)

    return stats
