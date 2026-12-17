import os
import sys

# Add current directory to path so boost_it is resolvable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boost_it.ui.views.main_window import App  # noqa: F401

# Quick Win #2: Re-export public constants so test suites can import them
from boost_it.ui.views.main_window import (  # noqa: F401
    SIDEBAR_ITEMS,
    TAB_COLUMNS,
    NAV_LABELS,
    C,
)
try:
    from boost_it.domain.how_to_fix_guides import HOW_TO_FIX_GUIDES  # noqa: F401
except ImportError:
    HOW_TO_FIX_GUIDES = {}

if __name__ == "__main__":
    from boost_it.ui.components.licence_panel import run_licence_gate
    if not run_licence_gate():
        sys.exit(0)
    app = App()
    app.mainloop()
