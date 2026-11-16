import os
import sys

root = r'c:\Users\Administrator\Desktop\MetaTitleExtension-20260305T132754Z-1-001\boost-it-local-py'

checks = [
    ('SEC-01', 'crawler.py', 669, 'logger.error'),
    ('SEC-02', 'boost_it/repositories/database.py', 918, 'cur.execute'),
    ('SEC-03', 'boost_it/controllers/dashboard_controller.py', 28, 'summary[clean_title]'),
    ('SEC-03_view', 'boost_it/ui/views/main_window.py', 2104, 'grouped.get'),
    ('ROB-01', 'boost_it/ui/views/main_window.py', 2848, 'webbrowser.open'),
    ('ICON-01', 'boost_it/ui/views/main_window.py', 134, 'SIDEBAR_ITEMS'),
    ('SEC-05', 'crawler.py', 25, '_is_safe_target_host'),
    ('SEC-06', 'boost_it/repositories/database.py', 457, '_safe_flush_with_isolation'),
    ('SEC-07', 'boost_it/ui/views/main_window.py', 844, 'export_to_excel'),
    ('SEC-08', 'boost_it/ui/views/main_window.py', 2310, 'SELECT url FROM pages WHERE title'),
    ('SEC-09', 'crawler.py', 178, 'fallback_session'),
    ('SEC-10', 'auditor.py', 198, 'ThreadPoolExecutor'),
    ('SEC-11', 'exporter.py', 188, 'filepath.endswith'),
    ('SEC-12', 'boost_it/repositories/database.py', 739, 'issue !='),
    ('ARCH-04', 'boost_it/ui/views/main_window.py', 260, 'CHECKPOINT'),
    ('DES-01', 'boost_it/ui/views/main_window.py', 27, 'C = {'),
    ('DES-02', 'boost_it/ui/views/main_window.py', 45, 'row_err'),
    ('DES-03', 'theme_bw.json', 218, 'button_hover_color'),
    ('COPY-01', 'boost_it/ui/views/main_window.py', 1, 'CTkToolTip'),
    ('A11Y-01', 'boost_it/ui/views/main_window.py', 455, 'takefocus'),
    ('A11Y-02', 'boost_it/ui/views/main_window.py', 2883, 'grab_set'),
    ('SEC-13', 'boost_it/ui/views/main_window.py', 131, 'HOW_TO_FIX_GUIDES'),
    ('SEC-16', 'Boost It Local.spec', 4, 'datas ='),
    ('ROB-06', 'boost_it/ui/views/main_window.py', 655, '_page_num'),
]

results = []

for check_id, rel_path, line_no, pattern in checks:
    fp = os.path.join(root, rel_path)
    if not os.path.exists(fp):
        results.append((check_id, 'FILE_NOT_FOUND', f'{rel_path} does not exist'))
        continue
    with open(fp, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()
    lines = content.splitlines()
    
    # Exact check around line_no
    start = max(0, line_no - 30)
    end = min(len(lines), line_no + 30)
    matching_lines = []
    for idx in range(start, end):
        if pattern.lower() in lines[idx].lower():
            matching_lines.append((idx + 1, lines[idx].strip()))
            
    if matching_lines:
        results.append((check_id, 'VERIFIED_NEAR_LINE', f'{rel_path}:{matching_lines[0][0]} -> {matching_lines[0][1]}'))
    elif pattern.lower() in content.lower():
        all_matches = [(i+1, l.strip()) for i, l in enumerate(lines) if pattern.lower() in l.lower()]
        results.append((check_id, 'VERIFIED_ELSEWHERE', f'{rel_path}: cited ~{line_no}, found at {all_matches[:2]}'))
    else:
        results.append((check_id, 'PATTERN_NOT_FOUND', f'pattern "{pattern}" not in {rel_path}'))

for r in results:
    print(f'[{r[0]}] {r[1]}: {r[2]}')
