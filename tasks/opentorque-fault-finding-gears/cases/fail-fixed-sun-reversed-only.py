"""Wrong: only the fault sun_reversed fixed, and only it reported. Must score 0.25."""

import runpy

EXPECT_SCORE = 0.25

runpy.run_path("/solution/solve.py", init_globals={'FIX': ['sun_reversed'], 'REPORT': 'fixed'})
