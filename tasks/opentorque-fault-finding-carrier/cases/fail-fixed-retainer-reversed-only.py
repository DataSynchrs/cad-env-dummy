"""Wrong: only the fault retainer_reversed fixed, and only it reported. Must score 0.25."""

import runpy

EXPECT_SCORE = 0.25

runpy.run_path("/solution/solve.py", init_globals={'FIX': ['retainer_reversed'], 'REPORT': 'fixed'})
