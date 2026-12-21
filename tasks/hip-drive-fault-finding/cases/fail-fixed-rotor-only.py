"""Partly right: only the left abduction drive's reversed rotor fixed, no report. Must score 0.2 (one of four faults fixed, 80 % share)."""

import runpy

EXPECT_SCORE = 0.2

runpy.run_path("/solution/solve.py", init_globals={"FIX": ["rotor_reversed"], "REPORT": None})
