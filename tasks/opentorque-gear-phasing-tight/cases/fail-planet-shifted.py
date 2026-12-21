"""Wrong: every gear right, but one planet moved 0.2 mm sideways off its bearing's axis to clear its teeth (only turns are allowed). Must score (n - 1) / n."""

import runpy

EXPECT_SCORE = 0.666667

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['move', 'planet_3', [0.2, 0.0, 0.0]]]})
