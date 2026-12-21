"""Wrong: every fault fixed, no report. Must score 0.8."""

import runpy

EXPECT_SCORE = 0.8

runpy.run_path("/solution/solve.py", init_globals={'REPORT': None})
