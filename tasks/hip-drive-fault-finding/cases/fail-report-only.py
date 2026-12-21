"""Partly right: every fault named correctly, the assembly saved unchanged. Must score 0.2 (the report share only)."""

import runpy

EXPECT_SCORE = 0.2

runpy.run_path("/solution/solve.py", init_globals={"FIX": []})
