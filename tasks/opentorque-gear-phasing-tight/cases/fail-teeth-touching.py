"""Wrong: every gear right except one planet, turned just past the edge of its clear range, its teeth into a mate's by a sliver. Must score (n - 1) / n."""

import runpy

EXPECT_SCORE = 0.666667

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['spin', 'planet_2', 0.6457]]})
