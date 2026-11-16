import re

with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Update session headers to use _CRAWL_UA after creation
session_creation = "session = create_pooled_session(concurrency)"
session_update = """session = create_pooled_session(concurrency)
    session.headers.update({"User-Agent": _CRAWL_UA})
"""
text = text.replace(session_creation, session_update)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
