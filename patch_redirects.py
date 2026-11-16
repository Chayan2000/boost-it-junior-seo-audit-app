import re

with open('crawler.py', 'r', encoding='utf-8') as f:
    content = f.read()

target = r'if len\(resp.history\) > 1:\n\s*row_issues.append\(f"\[Warning\] Redirect chain \(\{len\(resp.history\)\} hops\)"\)'

replacement = r'''if len(resp.history) > 1:
                        chain_str = " -> ".join([f"[{h.status_code}] {h.url}" for h in resp.history]) + f" -> [{resp.status_code}] {resp.url}"
                        row_issues.append(f"[Warning] Redirect chain ({len(resp.history)} hops): {chain_str}")'''

content = re.sub(target, replacement, content)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("crawler.py patched for redirect chains")
