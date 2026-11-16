import re

with open('boost_it/repositories/page_repository.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Modify base query in get_tab_query
old_base_pages = """        if tab == "Internal Links":"""
new_base_pages = """        if tab == "All Pages":
            base = "SELECT p.*, (SELECT count(*) FROM link_edges l WHERE l.target_url = p.url AND l.is_internal=True) as inlinks FROM pages p WHERE 1=1"
            col_map = {"url": "p.url", "title": "p.title", "inlinks": "inlinks", "crawl_depth": "p.crawl_depth"}
            default_cols = ["p.url", "p.title"]
        elif tab == "Sitemaps":
            base = "SELECT p.*, (SELECT count(*) FROM link_edges l WHERE l.target_url = p.url AND l.is_internal=True) as inlinks, CASE WHEN (SELECT count(*) FROM link_edges l WHERE l.target_url = p.url AND l.is_internal=True) = 0 THEN 'Orphan' ELSE 'Linked' END as is_orphan FROM pages p WHERE p.issues LIKE '%[Orphan]%' OR p.issues LIKE '%[Sitemap]%'"
            col_map = {"url": "p.url", "inlinks": "inlinks", "is_orphan": "is_orphan"}
            default_cols = ["p.url", "p.issues"]
        elif tab == "Internal Links":"""

text = text.replace(old_base_pages, new_base_pages)

# Replace "SELECT * FROM pages WHERE 1=1" for All pages if it exists at the bottom
text = text.replace('        else:\n            base = "SELECT * FROM pages WHERE 1=1"\n            col_map = {}\n            default_cols = ["url", "title"]', 
                    '        else:\n            base = "SELECT p.*, (SELECT count(*) FROM link_edges l WHERE l.target_url = p.url AND l.is_internal=True) as inlinks FROM pages p WHERE 1=1"\n            col_map = {"url": "p.url", "title": "p.title"}\n            default_cols = ["p.url", "p.title"]')

with open('boost_it/repositories/page_repository.py', 'w', encoding='utf-8') as f:
    f.write(text)
