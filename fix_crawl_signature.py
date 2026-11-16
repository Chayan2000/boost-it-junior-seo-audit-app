with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

old_sig = "def _crawl_worker(start_url, max_pages, max_depth, respect_robots, concurrency, db_engine, ui_queue, on_done):"
new_sig = "def _crawl_worker(start_url, max_pages, max_depth, respect_robots, concurrency, db_engine, ui_queue, on_done, settings=None):"
text = text.replace(old_sig, new_sig)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
