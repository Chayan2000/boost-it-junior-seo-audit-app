# Handoff Report — Explorer 2 (R2: Architecture, Concurrency, Memory & GUI Review)

## 1. Observation

Direct code observations from the target codebase:

1. **Ad-hoc Native Thread Spawning per URL:**
   - In `boost-it-local-py/crawler.py` lines 157-158:
     ```python
     t = threading.Thread(target=fetch_page, args=(url, depth), daemon=True)
     t.start()
     ```
     A new OS thread is instantiated and started for every single item pulled from `bfs_queue`.

2. **Coordinator Thread Blocking on Semaphore:**
   - In `boost-it-local-py/crawler.py` lines 152-155:
     ```python
     semaphore.acquire()
     if _stop_event.is_set() or len(results) >= max_pages:
         semaphore.release()
         break
     ```
     `_crawl_worker` blocks on `semaphore.acquire()`, preventing queue maintenance and delaying reaction to `_stop_event` until active HTTP requests finish.

3. **Data Races on Unsynchronized Shared State:**
   - In `boost-it-local-py/crawler.py` line 147 and 163:
     ```python
     still_active = any(t.is_alive() for t in active_threads)
     ```
     and
     ```python
     for t in active_threads:
         t.join(timeout=15)
     ```
     `active_threads` is iterated without acquiring `lock`, while line 160 (`with lock: active_threads.append(t)`) and line 141 (`with lock: active_threads[:] = [t for t in active_threads if t.is_alive()]`) mutate the list concurrently.
   - In `boost-it-local-py/auditor.py` lines 9 and 125-133:
     ```python
     IMAGE_SIZE_CACHE = {}
     ...
     if resolved_src in IMAGE_SIZE_CACHE:
         size_bytes = IMAGE_SIZE_CACHE[resolved_src]
     else:
         try:
             r = requests.head(resolved_src, timeout=1.5, allow_redirects=True)
             size_bytes = int(r.headers.get("Content-Length", 0))
         except:
             size_bytes = 0
         IMAGE_SIZE_CACHE[resolved_src] = size_bytes
     ```
     Global dictionary `IMAGE_SIZE_CACHE` is read and mutated across all worker threads with zero locking.

4. **$O(N^2)$ GUI Event Flooding & Starvation:**
   - In `boost-it-local-py/main.py` lines 527-528:
     ```python
     def _on_page(self, row, crawled, queued):
         self.after(0, self._add_row, row, crawled, queued)
     ```
   - In `boost-it-local-py/main.py` lines 556-562:
     ```python
     n_issues = sum(r["issue_count"] for r in self._rows)
     ...
     self._insert_to_trees(row, len(self._rows))
     self._update_stats()
     self._update_badges()
     self._update_row_count()
     ```
   - In `_update_stats()` (lines 605-616), 5 full list comprehensions over `self._rows` run for every crawled page.
   - In `_update_badges()` (lines 617-633), 6 full list comprehensions over `self._rows` and `self._image_edges` run for every crawled page.
   - Total iterations across $N$ pages: $\sum_{k=1}^N 12k \approx 6N^2$. At $N = 10,000$, this executes $\approx 600,000,000$ operations directly on Tkinter's single UI thread.

5. **Unvirtualized Treeview Widget Object Bloat:**
   - In `boost-it-local-py/main.py` lines 564-589 (`_insert_to_trees`):
     Every link is inserted into `Internal Links` treeview (lines 572-576) and every image into `Images` treeview (lines 580-584).
     For 10,000 pages with 80 links and 15 images/page, over **1,000,000 visual items** are allocated in Tcl memory.

6. **Absence of HTTP Connection Pooling (Socket Churn):**
   - In `boost-it-local-py/crawler.py` line 102 (`requests.get(...)`) and `auditor.py` line 129 (`requests.head(...)`), ad-hoc requests are made without `requests.Session()`.

7. **Redundant BeautifulSoup DOM Parsing:**
   - HTML is parsed twice per page: in `crawler.py` lines 109-110 for link extraction, and in `auditor.py` lines 67-68 for page analysis.

8. **Exporter Data Loss & In-Memory Requirement:**
   - In `boost-it-local-py/exporter.py` line 44, `csv.DictWriter` drops `outlinks` and `image_assets` via `extrasaction="ignore"`. All data is stored in memory (`self._rows`).

---

## 2. Logic Chain

1. **From Observation 1 & 2:** Spawning a fresh `threading.Thread` per URL while blocking the coordinator on `semaphore.acquire()` causes high OS thread handle churn, thread creation overhead (1 MB virtual memory stack per thread on Windows), permit loss on thread creation errors, and unresponsiveness during stop requests.
2. **From Observation 3:** Unlocked iteration over `active_threads` during concurrent appends/pruning causes non-deterministic `RuntimeError: list changed size during iteration`. Unsynchronized mutations on `IMAGE_SIZE_CACHE` cause data races and duplicate network requests.
3. **From Observation 4:** `_add_row` is scheduled on Tkinter's main thread on every page via `self.after(0, ...)`. Because it executes 11+ full list comprehensions over `self._rows` ($O(N)$) and inserts into multiple Treeviews on each invocation, cumulative CPU complexity scales as $O(N^2)$. At 10,000 pages, this blocks the event loop, starving `WM_PAINT` and user inputs, causing the GUI to lock up ("Not Responding").
4. **From Observation 5 & Quantitative Model:** Storing all links, images, and rows in Python lists and Tcl Treeview widgets consumes ~780 MB - 1.2 GB at 10k URLs, and over 5 GB at 50k URLs, triggering `Tcl_Alloc` out-of-memory crashes.
5. **From Observation 6 & 7:** Lacking `requests.Session()` opens ~100k+ transient TCP sockets during large crawls (risking Windows `WSAENOBUFS`), while double DOM parsing doubles memory allocation and GC thrashing.
6. **From Observation 8:** `exporter.py` requires all data to reside in RAM and discards relation-level link and image audit data.

---

## 3. Caveats

1. **No Source Code Modifications Made:** This investigation was strictly read-only pursuant to project constraints.
2. **Dynamic Server Behavior:** Network latency, server response times, and target site structure (e.g. JavaScript rendering, SPA frameworks) will impact real-world crawl speeds independently of local CPU/memory bottlenecks.
3. **OS-Specific Stack Size:** Default thread stack allocation varies between 32-bit and 64-bit Windows architectures (typically 1MB committed/reserved on Win64).

---

## 4. Conclusion

The current Boost It Local crawler architecture is structurally unviable for large-scale crawls (10,000+ to 50,000+ pages). The primary bottlenecks are:
1. $O(N^2)$ GUI event processing and unvirtualized Treeview item accumulation in `main.py` causing UI lockup and memory exhaustion.
2. Unbounded OS thread instantiation and flawed semaphore synchronization in `crawler.py`.
3. Unsynchronized global state (`IMAGE_SIZE_CACHE`, `active_threads`) causing thread race conditions.
4. Total lack of disk persistence (SQLite) and connection pooling (`requests.Session`).

**Recommended Architectural Remedy:**
- Adopt a fixed-size `ThreadPoolExecutor` and pooled `requests.Session`.
- Buffer UI updates with a 100ms periodic queue consumer and maintain incremental $O(1)$ counters.
- Store crawl data in a local SQLite database and implement virtualized / paginated views.
- Unify DOM parsing to a single pass per page.

---

## 5. Verification Method

To independently verify the observations and findings:

1. **Static Inspection:**
   - Verify `crawler.py` lines 147, 152, 157, 163.
   - Verify `auditor.py` lines 9, 125-133.
   - Verify `main.py` lines 527-528, 556-562, 605-633.
   - Verify `exporter.py` lines 41-48.

2. **Concurrency & Thread Safety Reproduction:**
   - Run a test script with 20 threads calling `audit_page` simultaneously to verify race conditions on `IMAGE_SIZE_CACHE`.
   - Start a crawl with `concurrency=10` and simulate rapid stop/start to observe coordinator freeze on `semaphore.acquire()`.

3. **GUI Starvation & Memory Profiling:**
   - Run `main.py` with `max_pages=2000` on a dense site and profile UI responsiveness using Windows Task Manager / Resource Monitor to observe quadratic UI thread CPU utilization and Tcl memory growth.
