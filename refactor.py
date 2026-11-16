import os

# 1. Read main.py
with open('main.py', 'r', encoding='utf-8') as f:
    main_code = f.read()

# 2. Rename database imports in main_code
main_code = main_code.replace('from database import ', 'from boost_it.repositories.database import ')

# 3. Write main_code to boost_it/ui/views/main_window.py
with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(main_code)

# 4. Create new main.py
new_main = '''import os
import sys

# Add current directory to path so boost_it is resolvable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boost_it.ui.views.main_window import App

if __name__ == "__main__":
    app = App()
    app.mainloop()
'''
with open('main.py', 'w', encoding='utf-8') as f:
    f.write(new_main)

# 5. Fix crawler.py and exporter.py
for file in ['crawler.py', 'exporter.py']:
    with open(file, 'r', encoding='utf-8') as f:
        code = f.read()
    code = code.replace('from database import ', 'from boost_it.repositories.database import ')
    code = code.replace('import database', 'import boost_it.repositories.database as database')
    with open(file, 'w', encoding='utf-8') as f:
        f.write(code)

print("Scaffold complete!")
