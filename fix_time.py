with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

bad_import = """    def fetch_page(url, depth):
        if _CRAWL_DELAY > 0:
            import time
            time.sleep(_CRAWL_DELAY)"""
good_import = """    def fetch_page(url, depth):
        if _CRAWL_DELAY > 0:
            time.sleep(_CRAWL_DELAY)"""
text = text.replace(bad_import, good_import)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
