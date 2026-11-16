with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

old_cols = '''    "All Pages": [
        ("TARGET URL", "url",                    430, "w"),
        ("Status",     "status_code",             68, "center"),
        ("PAGE TITLE", "title",                  280, "w"),'''

new_cols = '''    "All Pages": [
        ("TARGET URL", "url",                    350, "w"),
        ("Inlinks",    "inlinks",                 70, "center"),
        ("Depth",      "crawl_depth",             60, "center"),
        ("Status",     "status_code",             68, "center"),
        ("PAGE TITLE", "title",                  250, "w"),'''

text = text.replace(old_cols, new_cols)

# We also need a Sitemaps view. Let's add "Sitemaps" to SIDEBAR_SECTIONS and TAB_COLUMNS.
# Add to SIDEBAR_SECTIONS
old_sidebar = '''        SIDEBAR_SECTIONS = [
            ("Overview", [("\uE9D9", "Issues Dashboard"), ("\uE7C3", "All Pages"), ("\uE71C", "Issues Only"), ("\uE711", "Errors"), ("\uE7BA", "Warnings"), ("\uE946", "Notices")]),
            ("Content Audit",  [("\uE8D2", "Meta"), ("\uE7B3", "Headings"), ("\uEB9F", "Images"), ("\uE71B", "Links"), ("\uE8AB", "Internal Links")]),
            ("Technical SEO", [("\uE713", "Technical"), ("\uE8C8", "Duplicates"), ("\uE81C", "Server Logs")]),
        ]'''

new_sidebar = '''        SIDEBAR_SECTIONS = [
            ("Overview", [("\uE9D9", "Issues Dashboard"), ("\uE7C3", "All Pages"), ("\uE71C", "Issues Only"), ("\uE711", "Errors"), ("\uE7BA", "Warnings"), ("\uE946", "Notices")]),
            ("Content Audit",  [("\uE8D2", "Meta"), ("\uE7B3", "Headings"), ("\uEB9F", "Images"), ("\uE71B", "Links"), ("\uE8AB", "Internal Links")]),
            ("Technical SEO", [("\uE713", "Technical"), ("\uE8C8", "Duplicates"), ("\uE81C", "Server Logs"), ("\uE81E", "Sitemaps")]),
        ]'''

text = text.replace(old_sidebar, new_sidebar)

# Add to tab_mapping
old_mapping = '''        tab_mapping = {
            "pages": "All Pages", "errors": "Errors", "warnings": "Warnings",
            "notices": "Notices", "broken": "Technical", "no_alt": "Images"
        }'''
new_mapping = '''        tab_mapping = {
            "pages": "All Pages", "errors": "Errors", "warnings": "Warnings",
            "notices": "Notices", "broken": "Technical", "no_alt": "Images",
            "sitemaps": "Sitemaps"
        }'''
text = text.replace(old_mapping, new_mapping)

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
