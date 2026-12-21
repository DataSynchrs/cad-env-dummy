"""Wrong: the given document saved unchanged. Must score 0."""

import runpy

EXPECT_SCORE = 0

runpy.run_path("/solution/solve.py", init_globals={'FIX': []})
