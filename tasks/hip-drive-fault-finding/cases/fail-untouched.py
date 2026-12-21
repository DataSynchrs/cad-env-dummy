"""Wrong: the as-built document saved unchanged, no report. Must score 0 (nothing fixed, nothing reported)."""

import runpy

EXPECT_SCORE = 0

runpy.run_path("/solution/solve.py", init_globals={"FIX": [], "REPORT": None})
