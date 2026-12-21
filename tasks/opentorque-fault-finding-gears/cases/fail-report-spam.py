"""Wrong: nothing fixed, every part reported, one entry each. Must score 0."""

import runpy

EXPECT_SCORE = 0

runpy.run_path("/solution/solve.py", init_globals={'FIX': [], 'REPORT': 'spam'})
