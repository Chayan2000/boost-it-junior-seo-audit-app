with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add thread-local storage for Playwright
thread_local_pw = """
import threading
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
    return _pw_local.context
"""

# Insert thread_local_pw around imports
if "import threading" not in text[:500]:
    text = text.replace('import time', 'import time\n' + thread_local_pw)
else:
    # already there, just replace somewhere at the top
    text = text.replace('import queue', 'import queue\n' + thread_local_pw)

# Modify _crawl_worker
# It already extracts settings
old_settings = """    _CRAWL_REGEX = None
    if settings:"""
new_settings = """    _CRAWL_JS = False
    _CRAWL_REGEX = None
    if settings:
        _CRAWL_JS = settings.get("js_rendering", False)"""
text = text.replace(old_settings, new_settings)

# Now in `fetch_page(url, depth)` (or process_task), we handle JS rendering
# Where is `resp = session.get(url` ?
# It's inside a `try:` block
old_fetch = """            # Make the primary request
            resp = session.get(url, timeout=10, allow_redirects=True, max_redirects=10, stream=True)
            
            # Fallback mechanism if the default chrome120 fingerprint is blocked by a WAF (e.g. Cloudflare / Sucuri)
            if resp.status_code in (403, 401, 503) and getattr(session, "impersonate", None):"""

new_fetch = """            # Make the primary request
            if _CRAWL_JS:
                try:
                    ctx = get_pw_context(_CRAWL_UA)
                    if ctx:
                        page = ctx.new_page()
                        pw_resp = page.goto(url, timeout=15000, wait_until="networkidle")
                        
                        class PWRespWrapper:
                            def __init__(self, page, pw_resp, url):
                                self.status_code = pw_resp.status if pw_resp else 200
                                self.url = page.url
                                self.history = [] # For now, skip history in JS render
                                self.headers = pw_resp.headers if pw_resp else {}
                                self.text = page.content()
                                self.content = self.text.encode('utf-8')
                                self.elapsed = type('obj', (object,), {'total_seconds': lambda: 1.0})()
                            def close(self):
                                page.close()
                                
                        resp = PWRespWrapper(page, pw_resp, url)
                    else:
                        resp = session.get(url, timeout=10, allow_redirects=True, max_redirects=10, stream=True)
                except Exception as e:
                    logger.error(f"Playwright error for {url}: {e}")
                    resp = session.get(url, timeout=10, allow_redirects=True, max_redirects=10, stream=True)
            else:
                resp = session.get(url, timeout=10, allow_redirects=True, max_redirects=10, stream=True)
            
            # Fallback mechanism if the default chrome120 fingerprint is blocked by a WAF (e.g. Cloudflare / Sucuri)
            if not _CRAWL_JS and resp.status_code in (403, 401, 503) and getattr(session, "impersonate", None):"""

text = text.replace(old_fetch, new_fetch)

# Also need to make sure `resp.close()` works if it's our wrapper
text = text.replace("""            finally:
                r.close()""", """            finally:
                if hasattr(r, 'close'):
                    r.close()""")
text = text.replace("""            finally:
                resp.close()""", """            finally:
                if hasattr(resp, 'close'):
                    resp.close()""")
                    
with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
