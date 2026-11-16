import re

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

old_items = """    ("\uE81C", "Server Logs"),        # Clock / log
]"""
new_items = """    ("\uE81C", "Server Logs"),        # Clock / log
    ("\uE81E", "Sitemaps"),           # Sitemap / structure
]"""
text = text.replace(old_items, new_items)

old_sections = """            ("Technical SEO", [("\uE713", "Technical"), ("\uE8C8", "Duplicates"), ("\uE81C", "Server Logs")]),"""
new_sections = """            ("Technical SEO", [("\uE713", "Technical"), ("\uE8C8", "Duplicates"), ("\uE81C", "Server Logs"), ("\uE81E", "Sitemaps")]),"""
text = text.replace(old_sections, new_sections)

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
