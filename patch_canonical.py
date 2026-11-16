import re

with open('auditor.py', 'r', encoding='utf-8') as f:
    content = f.read()

target = r'''        if canon_resolved == url or \(final_url and canon_resolved == final_url\):
            row\["canonical_status"\] = "Self-Referencing"
        else:
            row\["canonical_status"\] = "Canonicalized"'''

replacement = r'''        if canon_resolved == url or (final_url and canon_resolved == final_url):
            row["canonical_status"] = "Self-Referencing"
        else:
            row["canonical_status"] = "Canonicalized"
            issues.append(f"[Notice] Canonicalized to {canon_resolved}")'''

content = re.sub(target, replacement, content)

with open('auditor.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("auditor.py patched for canonical conflicts")
