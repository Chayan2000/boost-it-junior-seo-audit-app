import sys, os
sys.path.insert(0, os.path.abspath('.'))

from boost_it.controllers.dashboard_controller import DashboardController

class MockDB:
    def get_connection(self):
        class MockCur:
            def execute(self, q): pass
            def fetchall(self):
                return [('http://a.com', '[Error] 404 Not Found (Page not found); [Warning] Missing Meta Description')]
        class MockConn:
            def cursor(self): return MockCur()
        return MockConn()

c = DashboardController(MockDB())
res = c.fetch_issues_summary()
print('DashboardController returns:')
print(res)

print('\nNow what does _render_issues_cards expect?')
sev_configs = [('Error', 'ERRORS'), ('Warning', 'WARNINGS'), ('Notice', 'NOTICES')]
for sev, title in sev_configs:
    print(f'grouped.get("{sev}", []):', res.get(sev, []))
