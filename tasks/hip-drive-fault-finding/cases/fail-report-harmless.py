"""Wrong in part: every fault fixed and reported, and the back panel (turned over, which is right) reported as a fault too. Must score 0.95 (one false entry cancels one named fault: 0.8 + 0.2 x 3/4)."""

import runpy

EXPECT_SCORE = 0.95

runpy.run_path("/solution/solve.py", init_globals={"REPORT": "plus_harmless"})
