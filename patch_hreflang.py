import re

with open('auditor.py', 'r', encoding='utf-8') as f:
    content = f.read()

target = r'''    hreflangs = soup\.find_all\("link", rel="alternate"\)
    invalid_hreflangs = False
    for link in hreflangs:
        if link\.get\("hreflang"\) and not link\.get\("href"\):
            invalid_hreflangs = True
    if invalid_hreflangs:
        issues\.append\("\[Error\] Invalid hreflang tags \(missing href\)"\)'''

replacement = r'''    hreflangs = soup.find_all("link", rel="alternate")
    invalid_hreflangs = False
    relative_hreflangs = False
    hreflang_count = 0
    for link in hreflangs:
        if link.get("hreflang"):
            hreflang_count += 1
            href = link.get("href", "")
            if not href:
                invalid_hreflangs = True
            elif not href.startswith("http"):
                relative_hreflangs = True
                
    if invalid_hreflangs:
        issues.append("[Error] Invalid hreflang tags (missing href)")
    if relative_hreflangs:
        issues.append("[Error] Hreflang tags must use absolute URLs")
    if hreflang_count > 0:
        issues.append(f"[Notice] Contains {hreflang_count} hreflang tags")'''

content = re.sub(target, replacement, content)

with open('auditor.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("auditor.py patched for hreflang")
