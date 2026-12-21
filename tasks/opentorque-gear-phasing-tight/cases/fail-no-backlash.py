"""Wrong: every gear right except one planet, turned 0.766 degrees from the solved pose: inside its clear range, but with only 0.2 degrees of play on one side. Must score (n - 1) / n."""

import runpy

EXPECT_SCORE = 0.666667

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['spin', 'planet_1', 0.3781]]})
