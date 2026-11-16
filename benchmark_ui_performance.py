#!/usr/bin/env python3
"""
benchmark_ui_performance.py - Automated UI Performance & Main-Thread Blocking Benchmark Harness

Designed for the Boost It Junior optimization project.
Features:
  - Dual-thread watchdog architecture:
      * Background daemon thread polling every 5ms comparing time.perf_counter()
        against main-thread heartbeat tick scheduled via app.after(5, tick).
      * Accurately detects and records any main-thread freeze >= 50ms.
      * Captures call stack of main thread via sys._current_frames()[main_thread_ident].
  - Headless Tkinter execution (--headless -> app.withdraw()).
  - Safe, isolated DuckDB execution using temporary copy of audit_session.duckdb.
  - Comprehensive operations benchmark:
      a. Tab switching across all main tabs.
      b. Filtering/searching table rows.
      c. Sorting columns.
      d. Duplicates detection and rendering.
      e. Badge count refreshing.
      f. Crawl finalization / checkpoint simulation.
  - CLI flags:
      --record-baseline <file.json>
      --compare-baseline <file.json>
      --headless
      --verbose
      --fail-on-blocks
      --db-path <path>
"""

import os
import sys
import time
import json
import shutil
import tempfile
import argparse
import threading
import traceback
from unittest.mock import patch

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.dirname(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import duckdb
from database import DuckDBStorageEngine
from main import App, TAB_COLUMNS


class UIWatchdog:
    """
    Dual-thread watchdog that detects and records main-thread blocking operations >= threshold_ms.
    A background daemon thread polls every poll_interval_ms, comparing time.perf_counter()
    against a main-thread heartbeat scheduled via app.after(5, tick).
    When elapsed time >= threshold_ms, the watchdog captures the call stack of the main thread.
    """

    def __init__(self, app, threshold_ms=50.0, poll_interval_ms=5.0, verbose=False):
        self.app = app
        self.threshold_ms = threshold_ms
        self.threshold_s = threshold_ms / 1000.0
        self.poll_interval_s = poll_interval_ms / 1000.0
        self.verbose = verbose

        self.main_thread_ident = threading.main_thread().ident
        self.running = False
        self.lock = threading.Lock()

        self.last_heartbeat = time.perf_counter()
        self.current_op = "idle"

        self.all_blocks = []
        self.current_op_blocks = []

        self._freeze_in_progress = False
        self._freeze_start = 0.0
        self._freeze_stack = None

        self._after_id = None
        self._thread = None

    def start(self):
        """Start the watchdog daemon thread and main-thread heartbeat."""
        self.running = True
        self.last_heartbeat = time.perf_counter()
        self._schedule_tick()
        self._thread = threading.Thread(
            target=self._watchdog_loop,
            name="UIWatchdogThread",
            daemon=True
        )
        self._thread.start()

    def _schedule_tick(self):
        if self.running:
            try:
                self._after_id = self.app.after(5, self._heartbeat_tick)
            except Exception:
                pass

    def _heartbeat_tick(self):
        """Executed on the Tkinter main thread every 5ms."""
        if not self.running:
            return
        now = time.perf_counter()
        with self.lock:
            prev = self.last_heartbeat
            self.last_heartbeat = now
            delta_s = now - prev

            if self._freeze_in_progress:
                # A freeze detected while the main thread was blocked has now ended
                duration_ms = (now - self._freeze_start) * 1000.0
                if duration_ms >= self.threshold_ms:
                    record = {
                        "operation": self.current_op,
                        "duration_ms": round(duration_ms, 2),
                        "start_timestamp": round(self._freeze_start, 4),
                        "end_timestamp": round(now, 4),
                        "stack": self._clean_stack(self._freeze_stack)
                    }
                    self.all_blocks.append(record)
                    self.current_op_blocks.append(record)
                    if self.verbose:
                        print(f"  [WATCHDOG FREEZE DETECTED] {duration_ms:.1f}ms in op '{self.current_op}'")
                self._freeze_in_progress = False
                self._freeze_stack = None
            elif delta_s >= self.threshold_s:
                # The main thread was blocked between tick intervals
                duration_ms = delta_s * 1000.0
                record = {
                    "operation": self.current_op,
                    "duration_ms": round(duration_ms, 2),
                    "start_timestamp": round(prev, 4),
                    "end_timestamp": round(now, 4),
                    "stack": ["(main thread blocked between heartbeat ticks)"]
                }
                self.all_blocks.append(record)
                self.current_op_blocks.append(record)
                if self.verbose:
                    print(f"  [WATCHDOG TICK FREEZE] {duration_ms:.1f}ms in op '{self.current_op}'")

        self._schedule_tick()

    def _watchdog_loop(self):
        """Executed on the background daemon thread, polling every poll_interval_s."""
        while self.running:
            time.sleep(self.poll_interval_s)
            now = time.perf_counter()
            with self.lock:
                elapsed_s = now - self.last_heartbeat
                if elapsed_s >= self.threshold_s:
                    if not self._freeze_in_progress:
                        self._freeze_in_progress = True
                        self._freeze_start = self.last_heartbeat
                        frame = sys._current_frames().get(self.main_thread_ident)
                        if frame:
                            self._freeze_stack = traceback.format_stack(frame)
                        else:
                            self._freeze_stack = ["(main thread frame unavailable)"]
                        if self.verbose:
                            print(f"  [WATCHDOG SAMPLING] Main thread blocked for {elapsed_s*1000:.1f}ms in '{self.current_op}'")

    def _clean_stack(self, raw_stack):
        if not raw_stack:
            return ["(no stack captured)"]
        return [line.rstrip() for line in raw_stack]

    def set_operation(self, op_name):
        with self.lock:
            self.current_op = op_name

    def consume_current_op_blocks(self):
        with self.lock:
            blocks = list(self.current_op_blocks)
            self.current_op_blocks = []
            return blocks

    def stop(self):
        """Cleanly shutdown the watchdog."""
        self.running = False
        if self._after_id:
            try:
                self.app.after_cancel(self._after_id)
            except Exception:
                pass
        with self.lock:
            if self._freeze_in_progress:
                now = time.perf_counter()
                duration_ms = (now - self._freeze_start) * 1000.0
                if duration_ms >= self.threshold_ms:
                    record = {
                        "operation": self.current_op,
                        "duration_ms": round(duration_ms, 2),
                        "start_timestamp": round(self._freeze_start, 4),
                        "end_timestamp": round(now, 4),
                        "stack": self._clean_stack(self._freeze_stack)
                    }
                    self.all_blocks.append(record)
                    self.current_op_blocks.append(record)
                self._freeze_in_progress = False


def setup_benchmark_database(source_db_path="audit_session.duckdb", target_pages=1000):
    """
    Creates an isolated copy of the database fixture in a temporary directory.
    If the database contains fewer than target_pages, enriches it with realistic mock
    crawled pages and server logs to ensure benchmark operations thoroughly exercise
    Treeview rendering up to the 1,000-row limit, duplicate grouping, and regex CTE queries.
    """
    temp_dir = tempfile.mkdtemp(prefix="boost_it_bench_")
    bench_db = os.path.join(temp_dir, "bench_session.duckdb")

    if os.path.exists(source_db_path):
        try:
            shutil.copy2(source_db_path, bench_db)
        except Exception as e:
            print(f"[BENCHMARK SETUP] Warning copying source db: {e}")

    engine = DuckDBStorageEngine(bench_db, reset=False)
    conn = engine.get_connection()
    cur = conn.cursor()

    try:
        cur.execute("SELECT count(*) FROM pages")
        current_pages = cur.fetchone()[0]
    except Exception:
        current_pages = 0

    if current_pages < target_pages:
        needed = target_pages - current_pages
        print(f"[BENCHMARK SETUP] Seeding {needed} realistic audit records to reach {target_pages} rows for load testing...")
        for i in range(current_pages, target_pages):
            is_error = (i % 20 == 0)
            is_warning = (i % 12 == 0 and not is_error)
            is_notice = (i % 15 == 0 and not is_error and not is_warning)
            status = 404 if is_error else (301 if i % 25 == 0 else 200)

            # Build realistic issues string
            issues_list = []
            if is_error:
                issues_list.append("[Error] HTTP 404")
            if is_warning:
                issues_list.append("[Warning] Missing meta description")
            if is_notice:
                issues_list.append("[Notice] Low word count")
            if i % 16 == 0:
                issues_list.append("[Warning] Missing H1")

            # Duplicate cluster patterns
            title = f"Duplicate Category Page Title Group {i % 40}" if (i % 3 == 0) else f"Unique Page Title {i} - Boost It Junior Testing"
            meta_desc = f"Duplicate description text shared across multiple pages group {i % 30}" if (i % 4 == 0) else f"Unique meta description for page {i} containing standard SEO description."

            engine.queue_record({
                "url": f"https://example.com/section/page_{i}",
                "status_code": status,
                "title": title,
                "title_length": len(title),
                "meta_description": meta_desc,
                "meta_description_length": len(meta_desc),
                "h1_count": 0 if (i % 16 == 0) else (2 if i % 18 == 0 else 1),
                "h1_text": f"Heading for page {i}" if (i % 16 != 0) else "",
                "word_count": 150 + (i * 7) % 1800,
                "issue_count": len(issues_list),
                "issues": "; ".join(issues_list),
                "title_issue": "Missing Title" if not title else "",
                "meta_description_issue": "Missing Meta Description" if not meta_desc else "",
                "heading_issue": "Missing H1" if (i % 16 == 0) else "",
                "images_without_alt": 2 if i % 7 == 0 else 0,
                "redirect_url": f"https://example.com/dest/{i}" if status == 301 else "",
                "is_indexable": (status == 200),
                "canonical": f"https://example.com/section/page_{i}",
                "canonical_status": "Self-Referencing" if (status == 200) else "Missing",
                "meta_robots": "index, follow" if (status == 200) else "noindex",
                "x_robots_tag": "",
                "lang": "en",
                "has_schema": (i % 2 == 0),
                "schema_types": "Article, Organization" if (i % 2 == 0) else "",
                "image_assets": [
                    {"url": f"https://example.com/images/asset_{i}_1.png", "alt": "Thumbnail", "size_bytes": 14500, "size_str": "14 KB", "issue": ""},
                    {"url": f"https://example.com/images/hero_{i}_2.png", "alt": "", "size_bytes": 450000, "size_str": "439 KB", "issue": "Large (>200KB); Missing Alt"}
                ],
                "links": [
                    {"url": f"https://example.com/section/page_{(i+1)%target_pages}", "status_code": 200, "redirect_url": ""}
                ],
                "internal_links": [
                    {"source_url": f"https://example.com/section/page_{i}", "target_url": f"https://example.com/section/page_{(i+1)%target_pages}", "anchor_text": f"Link to page {(i+1)%target_pages}", "rel": ""}
                ]
            })

        engine.stop_and_flush()

    # Ensure server_logs table has realistic data for Server Logs testing
    try:
        cur.execute("SELECT count(*) FROM server_logs")
        log_count = cur.fetchone()[0]
    except Exception:
        log_count = 0

    if log_count < 1000:
        log_file = os.path.join(temp_dir, "bench_access.log")
        with open(log_file, "w", encoding="utf-8") as lf:
            for j in range(2500):
                st = 200 if j % 10 != 0 else 404
                bot = "Googlebot/2.1" if j % 2 == 0 else "Bingbot/2.0"
                path = f"/section/page_{j}" if j < target_pages else f"/orphan_page_{j}"
                lf.write(f'66.249.66.1 - - [10/Sep/2026:12:00:00 +0000] "GET {path} HTTP/1.1" {st} 1234 "-" "{bot}"\n')
        engine.ingest_server_logs(log_file)

    conn.close()
    return engine, temp_dir, bench_db


class UIBenchmarkRunner:
    """Orchestrates benchmark operations, timings, and main-thread block detection."""

    def __init__(self, app, watchdog, verbose=False):
        self.app = app
        self.watchdog = watchdog
        self.verbose = verbose
        self.results = []

    def run_op(self, op_name, op_func):
        """Executes a single benchmark operation with watchdog tracking and event processing."""
        self.watchdog.set_operation(op_name)
        self.app.update()
        _ = self.watchdog.consume_current_op_blocks()

        t0 = time.perf_counter()
        try:
            op_func()
        except Exception as e:
            print(f"[BENCHMARK] Error during '{op_name}': {e}", file=sys.stderr)
            if self.verbose:
                traceback.print_exc()

        self.app.update()
        t1 = time.perf_counter()

        # Brief settle time to let main thread process idle tasks and watchdog detect any freeze
        time.sleep(0.015)
        self.app.update()

        op_duration_ms = (t1 - t0) * 1000.0
        blocks = self.watchdog.consume_current_op_blocks()

        res = {
            "name": op_name,
            "duration_ms": round(op_duration_ms, 2),
            "blocks_count": len(blocks),
            "max_block_ms": max([b["duration_ms"] for b in blocks], default=0.0),
            "blocks": blocks
        }
        self.results.append(res)
        return res

    def execute_all_benchmarks(self):
        """Executes the full suite of UI data loading and processing benchmarks."""

        # ── a. TAB SWITCHING OPERATIONS ──
        tabs_to_switch = [
            "All Pages",
            "Internal Links",
            "Images",
            "Server Logs",
            "Duplicates",
            "Issues Dashboard",
            "Errors",
            "Warnings",
            "Notices",
            "Links",
            "Technical"
        ]

        print("\n--- Running Tab Switching Benchmarks ---")
        for tab in tabs_to_switch:
            self.run_op(f"tab_switch_{tab.replace(' ', '_')}", lambda t=tab: self.app._select_tab(t))

        # ── b. FILTERING & SEARCHING OPERATIONS ──
        print("\n--- Running Search & Filter Benchmarks ---")
        def _search_all_pages_keyword():
            self.app._select_tab("All Pages")
            self.app.filter_col_var.set("All Columns")
            self.app.search_var.set("page")
            self.app._apply_search()

        self.run_op("search_all_pages_keyword", _search_all_pages_keyword)

        def _search_all_pages_status_col():
            self.app._select_tab("All Pages")
            self.app.filter_col_var.set("Status")
            self.app.search_var.set("200")
            self.app._apply_search()

        self.run_op("search_all_pages_status_column", _search_all_pages_status_col)

        def _search_images():
            self.app._select_tab("Images")
            self.app.filter_col_var.set("All Columns")
            self.app.search_var.set("png")
            self.app._apply_search()

        self.run_op("search_images_tab", _search_images)

        def _search_errors():
            self.app._select_tab("Errors")
            self.app.filter_col_var.set("All Columns")
            self.app.search_var.set("404")
            self.app._apply_search()

        self.run_op("search_errors_tab", _search_errors)

        # ── c. SORTING COLUMNS ──
        print("\n--- Running Column Sorting Benchmarks ---")
        def _sort_all_pages_url():
            self.app._select_tab("All Pages")
            tree = self.app._trees.get("All Pages")
            if tree:
                self.app._sort_tree(tree, "url")

        self.run_op("sort_all_pages_url", _sort_all_pages_url)

        def _sort_all_pages_status():
            self.app._select_tab("All Pages")
            tree = self.app._trees.get("All Pages")
            if tree:
                self.app._sort_tree(tree, "status_code")

        self.run_op("sort_all_pages_status_code", _sort_all_pages_status)

        def _sort_all_pages_word_count():
            self.app._select_tab("All Pages")
            tree = self.app._trees.get("All Pages")
            if tree:
                self.app._sort_tree(tree, "word_count")

        self.run_op("sort_all_pages_word_count", _sort_all_pages_word_count)

        def _sort_images_size():
            self.app._select_tab("Images")
            tree = self.app._trees.get("Images")
            if tree:
                self.app._sort_tree(tree, "size_bytes")

        self.run_op("sort_images_size_bytes", _sort_images_size)

        def _sort_server_logs_status():
            self.app._select_tab("Server Logs")
            self.app._sort_col = "status_code"
            self.app._sort_rev = True
            self.app._refresh_log_subview()

        self.run_op("sort_server_logs_status_code", _sort_server_logs_status)

        # ── d. DUPLICATES DETECTION & RENDERING ──
        print("\n--- Running Duplicates Detection Benchmarks ---")
        def _refresh_duplicates_panel():
            self.app._select_tab("Duplicates")
            self.app._update_dup_panel()

        self.run_op("duplicates_panel_aggregation_and_render", _refresh_duplicates_panel)

        # ── e. BADGE COUNT REFRESHING ──
        print("\n--- Running Badge Count Refresh Benchmarks ---")
        def _refresh_badges_sync():
            self.app._refresh_all_badges(async_mode=False)

        self.run_op("badge_counts_refresh_synchronous", _refresh_badges_sync)

        # ── f. CRAWL FINALIZATION & CHECKPOINT SIMULATION ──
        print("\n--- Running Crawl Finalization / Checkpoint Benchmarks ---")
        def _simulate_crawl_finish():
            self.app._finish(total=1000, stopped=False)

        self.run_op("crawl_finalization_finish_simulation", _simulate_crawl_finish)

        def _direct_checkpoint_and_flush():
            if self.app.db_engine:
                self.app.db_engine.stop_and_flush()
                if hasattr(self.app.db_engine, "_main_conn") and self.app.db_engine._main_conn:
                    self.app.db_engine._main_conn.execute("CHECKPOINT")

        self.run_op("database_flush_and_checkpoint", _direct_checkpoint_and_flush)

        return self.results


def print_summary_table(results, total_duration_ms, all_blocks, threshold_ms=50.0):
    """Prints a formatted summary table of all benchmarked operations."""
    sep = "=" * 88
    line = "-" * 88
    print("\n" + sep)
    print("                 BOOST IT JUNIOR UI BENCHMARK PERFORMANCE RESULTS")
    print(sep)
    print(f"{'Operation':<42} {'Duration (ms)':>14} {'Blocks >= 50ms':>16} {'Max Block (ms)':>14}")
    print(line)

    for r in results:
        name = r["name"]
        dur = f"{r['duration_ms']:.2f}"
        blocks = str(r["blocks_count"])
        max_b = f"{r['max_block_ms']:.2f}" if r["blocks_count"] > 0 else "0.00"
        print(f"{name:<42} {dur:>14} {blocks:>16} {max_b:>14}")

    print(line)
    total_blocks = len(all_blocks)
    max_block_overall = max([b["duration_ms"] for b in all_blocks], default=0.0)

    print("SUMMARY METRICS:")
    print(f"  Total Operations Executed: {len(results)}")
    print(f"  Total Benchmark Time:      {total_duration_ms:.2f} ms")
    print(f"  Total Main-Thread Blocks:  {total_blocks} (threshold >= {threshold_ms:.0f} ms)")
    print(f"  Maximum Block Duration:    {max_block_overall:.2f} ms")
    print(sep + "\n")


def print_comparison_table(current_summary, baseline_summary, current_results, baseline_results):
    """Compares current benchmark results against baseline JSON."""
    sep = "=" * 98
    line = "-" * 98
    print("\n" + sep)
    print("                    BASELINE COMPARISON PERFORMANCE REPORT")
    print(sep)
    print(f"{'Operation':<38} {'Baseline (ms)':>13} {'Current (ms)':>13} {'Delta (ms)':>15} {'Blocks (B->C)':>16}")
    print(line)

    base_map = {r["name"]: r for r in baseline_results}

    for cur in current_results:
        name = cur["name"]
        cur_dur = cur["duration_ms"]
        cur_blocks = cur["blocks_count"]

        if name in base_map:
            base = base_map[name]
            base_dur = base["duration_ms"]
            base_blocks = base["blocks_count"]
            delta = cur_dur - base_dur
            pct = (delta / base_dur * 100.0) if base_dur > 0 else 0.0
            delta_str = f"{delta:+.1f} ({pct:+.1f}%)"
            block_cmp = f"{base_blocks} -> {cur_blocks}"
            print(f"{name:<38} {base_dur:>13.2f} {cur_dur:>13.2f} {delta_str:>15} {block_cmp:>16}")
        else:
            print(f"{name:<38} {'N/A':>13} {cur_dur:>13.2f} {'NEW':>15} {f'0 -> {cur_blocks}':>16}")

    print(line)
    b_tot_time = baseline_summary.get("total_duration_ms", 0.0)
    c_tot_time = current_summary.get("total_duration_ms", 0.0)
    time_delta = c_tot_time - b_tot_time
    time_pct = (time_delta / b_tot_time * 100.0) if b_tot_time > 0 else 0.0

    b_blocks = baseline_summary.get("total_blocks_ge_50ms", 0)
    c_blocks = current_summary.get("total_blocks_ge_50ms", 0)

    b_max = baseline_summary.get("max_block_duration_ms", 0.0)
    c_max = current_summary.get("max_block_duration_ms", 0.0)

    print("OVERALL COMPARISON:")
    print(f"  Total Duration:     Baseline: {b_tot_time:.2f} ms | Current: {c_tot_time:.2f} ms | Delta: {time_delta:+.2f} ms ({time_pct:+.1f}%)")
    print(f"  Total Blocks >=50ms: Baseline: {b_blocks} -> Current: {c_blocks} ({c_blocks - b_blocks:+d} blocks)")
    print(f"  Max Block Duration: Baseline: {b_max:.2f} ms -> Current: {c_max:.2f} ms")
    print(sep + "\n")


def print_verbose_blocks(all_blocks):
    """Outputs call stacks and timestamps for every recorded block >= 50ms."""
    if not all_blocks:
        print("\n[VERBOSE] Zero main-thread blocks >= 50ms recorded.")
        return

    print("\n" + "=" * 80)
    print("              DETAILED MAIN-THREAD FREEZE CALL STACKS (>= 50ms)")
    print("=" * 80)
    for idx, block in enumerate(all_blocks, 1):
        print(f"\n[FREEZE #{idx}] Operation: '{block['operation']}' | Duration: {block['duration_ms']} ms")
        print(f"  Start: {block['start_timestamp']:.4f}s  |  End: {block['end_timestamp']:.4f}s")
        print("  Call Stack (Main Thread):")
        for line in block["stack"]:
            print(f"    {line}")
    print("=" * 80 + "\n")


def run_benchmark(
    record_baseline=None,
    compare_baseline=None,
    headless=True,
    verbose=False,
    fail_on_blocks=False,
    db_path="audit_session.duckdb"
):
    """
    Main entrypoint to execute the benchmark harness.
    Returns: (exit_code, summary_dict)
    """
    print(f"[BENCHMARK] Initializing benchmark environment (headless={headless}, db_path={db_path})...")
    engine, temp_dir, bench_db = setup_benchmark_database(db_path, target_pages=1000)

    app = None
    watchdog = None
    all_blocks = []
    results = []
    t_start = time.perf_counter()

    try:
        # Patch DuckDBStorageEngine so App() connects to the isolated benchmark database
        with patch("main.DuckDBStorageEngine", return_value=engine):
            app = App()
            if headless:
                app.withdraw()
            app.update()

        # Initialize and start watchdog
        watchdog = UIWatchdog(app, threshold_ms=50.0, poll_interval_ms=5.0, verbose=verbose)
        watchdog.start()

        # Execute operations
        runner = UIBenchmarkRunner(app, watchdog, verbose=verbose)
        results = runner.execute_all_benchmarks()

    finally:
        if watchdog:
            watchdog.stop()
            all_blocks = list(watchdog.all_blocks)

        if app:
            try:
                app.destroy()
            except Exception:
                pass

        if engine:
            try:
                engine.stop_and_flush()
                engine.close()
            except Exception:
                pass

        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass

    t_end = time.perf_counter()
    total_benchmark_duration_ms = (t_end - t_start) * 1000.0

    summary = {
        "total_operations": len(results),
        "total_duration_ms": round(total_benchmark_duration_ms, 2),
        "total_blocks_ge_50ms": len(all_blocks),
        "max_block_duration_ms": round(max([b["duration_ms"] for b in all_blocks], default=0.0), 2)
    }

    # Print summary table
    print_summary_table(results, total_benchmark_duration_ms, all_blocks)

    if verbose:
        print_verbose_blocks(all_blocks)

    # Record baseline if requested
    if record_baseline:
        baseline_data = {
            "benchmark_version": "1.0",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "environment": {
                "platform": sys.platform,
                "python_version": sys.version.split()[0],
                "threshold_ms": 50.0
            },
            "summary": summary,
            "operations": results,
            "all_blocks": all_blocks
        }
        with open(record_baseline, "w", encoding="utf-8") as f:
            json.dump(baseline_data, f, indent=2)
        print(f"[BENCHMARK] Baseline recorded successfully to: {os.path.abspath(record_baseline)}")

    # Compare baseline if requested
    if compare_baseline:
        if not os.path.exists(compare_baseline):
            print(f"[BENCHMARK ERROR] Baseline file not found: {compare_baseline}", file=sys.stderr)
            return 1, summary

        with open(compare_baseline, "r", encoding="utf-8") as f:
            baseline_data = json.load(f)

        print_comparison_table(
            summary,
            baseline_data.get("summary", {}),
            results,
            baseline_data.get("operations", [])
        )

    # Determine exit code
    exit_code = 0
    if fail_on_blocks and summary["total_blocks_ge_50ms"] > 0:
        print(f"[BENCHMARK FAILURE] Detected {summary['total_blocks_ge_50ms']} blocks >= 50ms with --fail-on-blocks enabled.")
        exit_code = 1

    return exit_code, summary


def main():
    parser = argparse.ArgumentParser(
        description="Boost It Junior UI Performance & Main-Thread Blocking Benchmark Harness"
    )
    parser.add_argument(
        "--record-baseline",
        type=str,
        default=None,
        help="Path to output JSON file to record baseline timings and main-thread blocks"
    )
    parser.add_argument(
        "--compare-baseline",
        type=str,
        default=None,
        help="Path to baseline JSON file to compare current benchmark timings against"
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=False,
        help="Run benchmark in headless mode using app.withdraw()"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        default=False,
        help="Output detailed freeze call stacks and real-time watchdog events"
    )
    parser.add_argument(
        "--fail-on-blocks",
        action="store_true",
        default=False,
        help="Exit with code 1 if any main-thread freeze >= 50ms is detected"
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default="audit_session.duckdb",
        help="Path to source DuckDB audit session fixture"
    )

    args = parser.parse_args()

    exit_code, _ = run_benchmark(
        record_baseline=args.record_baseline,
        compare_baseline=args.compare_baseline,
        headless=args.headless,
        verbose=args.verbose,
        fail_on_blocks=args.fail_on_blocks,
        db_path=args.db_path
    )
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
