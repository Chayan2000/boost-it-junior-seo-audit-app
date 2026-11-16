import re
import collections

file_path = 'boost_it/ui/views/main_window.py'
with open(file_path, encoding='utf-8') as f:
    lines = f.readlines()

print(f"Total lines: {len(lines)}")

# 1. Colors
hex_re = re.compile(r'#[0-9a-fA-F]{3,8}\b')
named_color_re = re.compile(r'\b(fg_color|text_color|border_color|hover_color|bg|fg|fill|background|foreground)\s*=\s*["\']([a-zA-Z0-9_#]+)["\']')

hardcoded_colors = collections.defaultdict(list)
for idx, line in enumerate(lines, 1):
    for match in hex_re.findall(line):
        hardcoded_colors[match.upper()].append(idx)
    for prop, val in named_color_re.findall(line):
        hardcoded_colors[f"{prop}={val}"].append(idx)

print("\n--- Hardcoded Colors in main_window.py ---")
for col, lnos in sorted(hardcoded_colors.items(), key=lambda x: len(x[1]), reverse=True):
    print(f"  {col}: {len(lnos)} occurrences (e.g. lines {lnos[:5]})")

# 2. Fonts
font_re = re.compile(r'font\s*=\s*(\([^\)]+\)|ctk\.CTkFont\([^\)]+\)|["\'][^"\']+["\'])')
fonts = collections.defaultdict(list)
for idx, line in enumerate(lines, 1):
    for match in font_re.findall(line):
        fonts[match].append(idx)

print("\n--- Font Declarations in main_window.py ---")
for fnt, lnos in sorted(fonts.items(), key=lambda x: len(x[1]), reverse=True):
    print(f"  {fnt}: {len(lnos)} occurrences (e.g. lines {lnos[:4]})")

# 3. Icons / Segoe MDL2 Assets
icon_lines = []
for idx, line in enumerate(lines, 1):
    if 'Segoe' in line or 'MDL2' in line:
        icon_lines.append((idx, line.strip()))

print(f"\n--- Icon / Segoe MDL2 lines ({len(icon_lines)}) ---")
for idx, l in icon_lines[:20]:
    print(f"  Line {idx}: {l[:100]}")

# 4. Tooltips
tooltip_lines = [idx for idx, line in enumerate(lines, 1) if 'tooltip' in line.lower()]
print(f"\n--- Tooltips in main_window.py: {len(tooltip_lines)} lines ---")
for idx in tooltip_lines[:15]:
    print(f"  Line {idx}: {lines[idx-1].strip()[:100]}")

# 5. Focus / Keyboard accessibility
kb_lines = [idx for idx, line in enumerate(lines, 1) if any(k in line for k in ['<Key', '<Return>', '<Tab>', '<Escape>', 'focus_set', 'focus_get', 'takefocus'])]
print(f"\n--- Keyboard bindings / focus: {len(kb_lines)} lines ---")
for idx in kb_lines[:20]:
    print(f"  Line {idx}: {lines[idx-1].strip()[:100]}")
