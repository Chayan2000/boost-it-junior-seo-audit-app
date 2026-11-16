import re

with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Replace the thread_local block
old_pw_local = """import threading
_pw_local = threading.local()

def get_pw_context(ua):
    if not hasattr(_pw_local, 'pw'):
        try:
            from playwright.sync_api import sync_playwright
            _pw_local.pw = sync_playwright().start()
            _pw_local.browser = _pw_local.pw.chromium.launch(headless=True)
            _pw_local.context = _pw_local.browser.new_context(user_agent=ua)
        except Exception as e:
            logger.error(f"Failed to start Playwright: {e}")
            return None
    return _pw_local.context"""

new_pw_local = """import threading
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
            return None
    return _pw_local.context

def cleanup_playwright():
    with _pw_lock:
        for pw, browser in _pw_instances:
            try:
                browser.close()
                pw.stop()
            except Exception:
                pass
        _pw_instances.clear()
"""

text = text.replace(old_pw_local, new_pw_local)

# Call cleanup_playwright in the finally block of _crawl_worker
old_finally = """    finally:
        if db_engine:
            db_engine.stop_and_flush()
        on_done(crawled_count, _stop_event.is_set())"""

new_finally = """    finally:
        cleanup_playwright()
        if db_engine:
            db_engine.stop_and_flush()
        on_done(crawled_count, _stop_event.is_set())"""

text = text.replace(old_finally, new_finally)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
