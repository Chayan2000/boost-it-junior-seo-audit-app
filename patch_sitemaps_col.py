with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

sitemaps_col = '''
    "Sitemaps": [
        ("TARGET URL", "url",                    430, "w"),
        ("Inlinks",    "inlinks",                 70, "center"),
        ("Status",     "status_code",             68, "center"),
        ("Is Orphan",  "is_orphan",              120, "center"),
        ("Issues",     "issues",                 350, "w"),
    ],'''

text = text.replace('TAB_COLUMNS = {', 'TAB_COLUMNS = {' + sitemaps_col)

# Also need to add Sitemaps to badge_counts
text = text.replace('self.badge_counts = {k: 0 for k in [i[1] for i in SIDEBAR_ITEMS]}', 
                    'self.badge_counts = {k: 0 for k in [i[1] for i in SIDEBAR_ITEMS] + ["Sitemaps"]}')

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
