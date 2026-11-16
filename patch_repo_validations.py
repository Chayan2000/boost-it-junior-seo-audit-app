import re

with open('boost_it/repositories/page_repository.py', 'r', encoding='utf-8') as f:
    text = f.read()

new_methods = """
    def validate_canonicals(self):
        \"\"\"
        Validates that canonical URLs point to 200 OK pages and detects loops.
        \"\"\"
        try:
            conn = self.db.get_connection()
            # Broken canonical
            conn.execute(\"\"\"
                UPDATE pages 
                SET issues = issues || ' [Error] Broken Canonical (4xx/5xx)',
                    issue_count = issue_count + 1
                WHERE canonical != '' 
                  AND issues NOT LIKE '%[Error] Broken Canonical%'
                  AND canonical IN (
                      SELECT url FROM pages WHERE status_code >= 400 OR status_code = 0
                  )
            \"\"\")
            # Redirected canonical
            conn.execute(\"\"\"
                UPDATE pages 
                SET issues = issues || ' [Warning] Redirected Canonical',
                    issue_count = issue_count + 1
                WHERE canonical != '' 
                  AND issues NOT LIKE '%[Warning] Redirected Canonical%'
                  AND canonical IN (
                      SELECT url FROM pages WHERE status_code IN (301, 302, 307, 308)
                  )
            \"\"\")
            # Canonical loop (A -> B -> A)
            conn.execute(\"\"\"
                UPDATE pages 
                SET issues = issues || ' [Error] Canonical Loop Detected',
                    issue_count = issue_count + 1
                WHERE canonical != '' 
                  AND issues NOT LIKE '%[Error] Canonical Loop Detected%'
                  AND url IN (
                      SELECT p1.url FROM pages p1
                      JOIN pages p2 ON p1.canonical = p2.url
                      WHERE p2.canonical = p1.url AND p1.url != p2.url
                  )
            \"\"\")
            conn.commit()
        except Exception as e:
            print(f"Error validating canonicals: {e}")

    def validate_hreflangs(self):
        \"\"\"
        Validates bidirectional hreflang reciprocity.
        If Page A links to Page B with hreflang, Page B must link to Page A with hreflang.
        \"\"\"
        try:
            conn = self.db.get_connection()
            conn.execute(\"\"\"
                UPDATE pages
                SET issues = issues || ' [Error] Missing Hreflang Return Link',
                    issue_count = issue_count + 1
                WHERE issues NOT LIKE '%[Error] Missing Hreflang Return Link%'
                  AND id IN (
                    SELECT DISTINCT pA.id
                    FROM pages pA
                    JOIN link_edges lA ON lA.source_page_id = pA.id
                    JOIN pages pB ON pB.url = lA.target_url
                    WHERE lA.rel LIKE 'hreflang:%'
                      AND NOT EXISTS (
                          SELECT 1 FROM link_edges lB
                          WHERE lB.source_page_id = pB.id
                            AND lB.target_url = pA.url
                            AND lB.rel LIKE 'hreflang:%'
                      )
                  )
            \"\"\")
            conn.commit()
        except Exception as e:
            print(f"Error validating hreflangs: {e}")
"""

text = text.replace('    def calculate_orphans(self):', new_methods + '\n    def calculate_orphans(self):')

with open('boost_it/repositories/page_repository.py', 'w', encoding='utf-8') as f:
    f.write(text)
