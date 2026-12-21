"""Partly right: every fault fixed, no report. Must score 0.8 (the repair share only)."""

import runpy

EXPECT_SCORE = 0.8

runpy.run_path("/solution/solve.py", init_globals={"REPORT": None})
