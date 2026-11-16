import re

with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add delay and regex logic
old_fetch = "    def fetch_page(url, depth):"
new_fetch = """    def fetch_page(url, depth):
        if _CRAWL_DELAY > 0:
            import time
            time.sleep(_CRAWL_DELAY)
        if _CRAWL_REGEX and _CRAWL_REGEX.search(url):
            logger.info(f"Skipping {url} due to regex ignore pattern.")
            return None"""

text = text.replace(old_fetch, new_fetch)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
