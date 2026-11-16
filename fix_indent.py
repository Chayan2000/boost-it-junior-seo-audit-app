with open('crawler.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i in range(418, 421):
    if lines[i].startswith('        if is_redirect:'):
        lines[i] = '                if is_redirect:\n'

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
