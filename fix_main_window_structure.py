import sys
with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find _start_crawl
start_crawl_idx = -1
for i, line in enumerate(lines):
    if line.startswith('    def _start_crawl(self):'):
        start_crawl_idx = i
        break

# Find _save_audit (first one)
save_audit_1_idx = -1
for i, line in enumerate(lines):
    if line.startswith('    def _save_audit(self):') and i > start_crawl_idx:
        save_audit_1_idx = i
        break

# Find stat_pages = 0 (the one after the first load_audit)
stat_pages_idx = -1
for i in range(save_audit_1_idx, len(lines)):
    if 'self.stat_pages = 0' in lines[i]:
        stat_pages_idx = i
        break

# Find _stop_crawl
stop_crawl_idx = -1
for i, line in enumerate(lines):
    if line.startswith('    def _stop_crawl(self):'):
        stop_crawl_idx = i
        break

# Find _clear_audit
clear_audit_idx = -1
for i, line in enumerate(lines):
    if line.startswith('    def _clear_audit(self):'):
        clear_audit_idx = i
        break

# Find second _save_audit
save_audit_2_idx = -1
for i, line in enumerate(lines):
    if line.startswith('    def _save_audit(self):') and i > clear_audit_idx:
        save_audit_2_idx = i
        break

# Find rest of clear_audit
reset_counters_idx = -1
for i in range(save_audit_2_idx, len(lines)):
    if 'self.stat_pages   = 0' in lines[i]:
        reset_counters_idx = i
        break

# Find _on_done
on_done_idx = -1
for i, line in enumerate(lines):
    if line.startswith('    def _on_done(self, total, stopped):'):
        on_done_idx = i
        break

print(f"start_crawl_idx: {start_crawl_idx}")
print(f"save_audit_1_idx: {save_audit_1_idx}")
print(f"stat_pages_idx: {stat_pages_idx}")
print(f"stop_crawl_idx: {stop_crawl_idx}")
print(f"clear_audit_idx: {clear_audit_idx}")
print(f"save_audit_2_idx: {save_audit_2_idx}")
print(f"reset_counters_idx: {reset_counters_idx}")
print(f"on_done_idx: {on_done_idx}")

# Reconstruction
new_lines = []
new_lines.extend(lines[:save_audit_1_idx]) # _start_crawl up to while empty loop
new_lines.extend(lines[stat_pages_idx:stop_crawl_idx]) # The rest of _start_crawl
new_lines.extend(lines[save_audit_1_idx:stat_pages_idx]) # _save_audit and _load_audit
new_lines.extend(lines[stop_crawl_idx:save_audit_2_idx]) # _stop_crawl up to clear audit while empty loop
new_lines.extend(lines[reset_counters_idx:on_done_idx]) # the rest of _clear_audit
new_lines.extend(lines[on_done_idx:]) # the rest of the file

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print("FIXED!")
