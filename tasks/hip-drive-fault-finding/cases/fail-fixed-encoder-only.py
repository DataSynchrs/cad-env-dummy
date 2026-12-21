"""Partly right: only the right abduction drive's turned encoder module fixed, no report. Must score 0.2."""

import runpy

EXPECT_SCORE = 0.2

runpy.run_path("/solution/solve.py", init_globals={"FIX": ["encoder_turned"], "REPORT": None})
