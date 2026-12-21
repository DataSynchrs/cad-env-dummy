"""Wrong in part: every fault fixed and correctly reported, but one screw that held the right abduction drive's housing correctly lifted 1 mm. Must score 0.8 (the broken sub-system cancels one repair: 0.8 x 3/4 + 0.2)."""

import runpy

EXPECT_SCORE = 0.8

runpy.run_path("/solution/solve.py", init_globals={"BREAK": True})
