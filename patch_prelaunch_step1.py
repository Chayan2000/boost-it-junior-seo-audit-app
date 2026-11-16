import re

with open(r'boost_it\ui\views\main_window.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Add "Pre-Launch" to SIDEBAR_SECTIONS
old_sections = '''        SIDEBAR_SECTIONS = [
            ("Overview", [("\\uE9D9", "Issues Dashboard"), ("\\uE7C3", "All Pages"), ("\\uE71C", "Issues Only"), ("\\uE711", "Errors"), ("\\uE7BA", "Warnings"), ("\\uE946", "Notices")]),
            ("Content Audit",  [("\\uE8D2", "Meta"), ("\\uE7B3", "Headings"), ("\\uEB9F", "Images"), ("\\uE71B", "Links"), ("\\uE8AB", "Internal Links")]),
            ("Technical SEO", [("\\uE713", "Technical"), ("\\uE8C8", "Duplicates"), ("\\uE81C", "Server Logs")]),
        ]'''

new_sections = '''        SIDEBAR_SECTIONS = [
            ("Overview", [("\\uE9D9", "Issues Dashboard"), ("\\uE7C3", "All Pages"), ("\\uE71C", "Issues Only"), ("\\uE711", "Errors"), ("\\uE7BA", "Warnings"), ("\\uE946", "Notices")]),
            ("Content Audit",  [("\\uE8D2", "Meta"), ("\\uE7B3", "Headings"), ("\\uEB9F", "Images"), ("\\uE71B", "Links"), ("\\uE8AB", "Internal Links")]),
            ("Technical SEO", [("\\uE713", "Technical"), ("\\uE8C8", "Duplicates"), ("\\uE81C", "Server Logs")]),
            ("Agency Tools", [("\\uE930", "Pre-Launch Checklist")]),
        ]'''

content = content.replace(old_sections, new_sections)

# 2. Wire up the frame builder for the new tab
old_frame_builder = '''            elif label == "Issues Dashboard":
                self._build_issues_dashboard_frame(f)
            else:
                self._trees[label] = self._build_tree_frame(f, TAB_COLUMNS.get(label, []))'''

new_frame_builder = '''            elif label == "Issues Dashboard":
                self._build_issues_dashboard_frame(f)
            elif label == "Pre-Launch Checklist":
                self._build_prelaunch_frame(f)
            else:
                self._trees[label] = self._build_tree_frame(f, TAB_COLUMNS.get(label, []))'''

content = content.replace(old_frame_builder, new_frame_builder)

# 3. Wire up _select_tab to refresh checklist when clicked
old_select_tab_end = '''        if label == "Server Logs":
            self._refresh_log_subview()
        elif label == "Duplicates":
            self._update_dup_panel()
        elif label == "Issues Dashboard":
            self._update_issues_dashboard()
        else:
            self._apply_search()'''

new_select_tab_end = '''        if label == "Server Logs":
            self._refresh_log_subview()
        elif label == "Duplicates":
            self._update_dup_panel()
        elif label == "Issues Dashboard":
            self._update_issues_dashboard()
        elif label == "Pre-Launch Checklist":
            self._refresh_prelaunch_checklist()
        else:
            self._apply_search()'''

content = content.replace(old_select_tab_end, new_select_tab_end)

# 4. Also hide tabs_header for Pre-Launch Checklist like Issues Dashboard
old_hide_header = '''            if label == "Issues Dashboard":
                if self._tabs_header.winfo_manager():
                    self._tabs_header.pack_forget()
            else:
                if not self._tabs_header.winfo_manager():
                    self._tabs_header.pack(fill="x", pady=(0, 6), before=self._tabs_content_container)'''

new_hide_header = '''            if label in ("Issues Dashboard", "Pre-Launch Checklist"):
                if self._tabs_header.winfo_manager():
                    self._tabs_header.pack_forget()
            else:
                if not self._tabs_header.winfo_manager():
                    self._tabs_header.pack(fill="x", pady=(0, 6), before=self._tabs_content_container)'''

content = content.replace(old_hide_header, new_hide_header)

with open(r'boost_it\ui\views\main_window.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Step 1: Sidebar + frame wiring done")
