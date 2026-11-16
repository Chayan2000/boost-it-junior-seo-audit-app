import re

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

old_done = """            from boost_it.repositories.page_repository import PageRepository
            repo = PageRepository(self.db_engine)
            repo.calculate_orphans()"""
new_done = """            from boost_it.repositories.page_repository import PageRepository
            repo = PageRepository(self.db_engine)
            repo.calculate_orphans()
            repo.validate_canonicals()
            repo.validate_hreflangs()"""

text = text.replace(old_done, new_done)

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
