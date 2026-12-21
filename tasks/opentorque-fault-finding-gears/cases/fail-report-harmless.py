"""Wrong: every fault fixed and reported, plus one harmless difference reported as a fault. Must score 0.8 + 0.2 * (n - 1) / n."""

import runpy

EXPECT_SCORE = 0.95

runpy.run_path("/solution/solve.py", init_globals={'REPORT': 'plus_harmless'})
