import re

path = r'C:\Users\Administrator\.gemini\antigravity\brain\f05310f3-cc4a-49e9-b8b9-a4e8b2933622\task_list.md'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

text = re.sub(r'- \[ \] \*\*AUD-CQ-01\*\*', '- [x] **AUD-CQ-01**', text)
text = re.sub(r'- \[ \] \*\*AUD-CQ-03\*\*', '- [x] **AUD-CQ-03**', text)
text = re.sub(r'- \[ \] \*\*PERF-PKG-01\*\*', '- [x] **PERF-PKG-01**', text)
text = re.sub(r'- \[ \] \*\*PERF-NET-01\*\*', '- [x] **PERF-NET-01**', text)
text = re.sub(r'- \[ \] \*\*PERF-CRAWL-02\*\*', '- [x] **PERF-CRAWL-02**', text)
text = re.sub(r'- \[ \] \*\*UX-FLAW-04\*\*', '- [x] **UX-FLAW-04**', text)
text = re.sub(r'- \[ \] \*\*UX-FLAW-05\*\*', '- [x] **UX-FLAW-05**', text)
text = re.sub(r'- \[ \] \*\*UX-FLAW-06\*\*', '- [x] **UX-FLAW-06**', text)

with open(path, 'w', encoding='utf-8') as f:
    f.write(text)
