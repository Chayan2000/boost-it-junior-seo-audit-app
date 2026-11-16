import re

with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add calculate_orphans to _on_done
old_done = """        self.start_btn.configure(state="normal", fg_color=C["brand"], text_color="#111114")
        self.pause_btn.configure(text="Pause", state="disabled")"""

new_done = """        self.start_btn.configure(state="normal", fg_color=C["brand"], text_color="#111114")
        self.pause_btn.configure(text="Pause", state="disabled")
        try:
            from boost_it.repositories.page_repository import PageRepository
            repo = PageRepository(self.db_engine)
            repo.calculate_orphans()
        except Exception as e:
            print("Error calculating orphans:", e)
"""
text = text.replace(old_done, new_done)

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
