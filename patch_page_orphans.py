import re

with open('boost_it/repositories/page_repository.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add calculate_orphans method
new_method = """
    def calculate_orphans(self):
        \"\"\"
        Identifies orphan pages and sitemap-only pages.
        An orphan is a page that exists in the pages table but has no internal link edges pointing to it,
        and it's not the start URL (depth 0).
        \"\"\"
        try:
            conn = self.db.get_connection()
            # Update issues string for orphans
            conn.execute(\"\"\"
                UPDATE pages 
                SET issues = issues || ' [Orphan]',
                    issue_count = issue_count + 1
                WHERE crawl_depth > 0 
                  AND issues NOT LIKE '%[Orphan]%'
                  AND url NOT IN (
                      SELECT target_url FROM link_edges WHERE is_internal = True
                  )
            \"\"\")
            conn.commit()
        except Exception as e:
            print(f"Error calculating orphans: {e}")

"""

text = text.replace('class PageRepository:', 'class PageRepository:\n' + new_method)

with open('boost_it/repositories/page_repository.py', 'w', encoding='utf-8') as f:
    f.write(text)
