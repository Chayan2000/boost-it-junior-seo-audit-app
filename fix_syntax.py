import re

with open('crawler.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
skip = False
for i, line in enumerate(lines):
    if line.strip() == "# Append collected row_issues":
        skip = True
        continue
    if skip:
        # skip next 4 lines
        if "row[\"issue_count\"]" in line:
            skip = False
        continue
    
    if line.startswith("    def process_task(task_url, depth, internal):"):
        new_lines.append(line)
        new_lines.append("        row_issues = []\n")
        continue

    # At the end, after `row = audit_page(...)`
    # Let's find `row["depth"] = depth`
    if line.strip() == 'row["depth"] = depth':
        new_lines.append(line)
        new_lines.append("""
        if row_issues:
            existing = row.get("issues", "")
            row["issues"] = existing + " " + " ".join(row_issues)
            row["issue_count"] = row.get("issue_count", 0) + len(row_issues)
""")
        continue
    
    # Fix the `row["issues"] = " ".join(row_issues)` which I incorrectly added earlier
    if line.strip() == 'row["issues"] = " ".join(row_issues) + " " + "[Error] Circular redirect detected"':
        new_lines.append('        row["issues"] = "[Error] Circular redirect detected"\n')
        continue

    new_lines.append(line)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
