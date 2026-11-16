with open('crawler.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, line in enumerate(lines):
    if line.startswith('        row["issues"] = "[Error] Circular redirect detected"'):
        lines[i] = '            row["issues"] = "[Error] Circular redirect detected"\n'

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
