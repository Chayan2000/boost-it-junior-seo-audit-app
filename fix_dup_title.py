with open(r'boost_it\ui\views\main_window.py', 'r', encoding='utf-8') as f:
    content = f.read()

old_q = "\"SELECT COUNT(*) FROM (SELECT title FROM pages WHERE title IS NOT NULL AND title != \\'\\' GROUP BY LOWER(title) HAVING COUNT(*) > 1)\""
new_q = "\"SELECT COUNT(*) FROM (SELECT LOWER(title) as t FROM pages WHERE title IS NOT NULL AND title != '' GROUP BY LOWER(title) HAVING COUNT(*) > 1)\""

content = content.replace(old_q, new_q)

with open(r'boost_it\ui\views\main_window.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed")
