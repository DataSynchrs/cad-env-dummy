"""Wrong: every gear right, but the carrier's end plate moved 0.3 mm down (a sub-system that was right is now wrong). Must score (n - 1) / n."""

import runpy

EXPECT_SCORE = 0.666667

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['slide_by', 'carrier_c', -0.3]]})
