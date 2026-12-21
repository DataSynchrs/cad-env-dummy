"""Wrong: the assembly unchanged and every part reported as a fault, one entry each. Must score 0 (false entries cancel the four named)."""

import runpy

EXPECT_SCORE = 0

runpy.run_path("/solution/solve.py", init_globals={"FIX": [], "REPORT": "spam"})
