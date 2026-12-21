"""Wrong: every gear turned back except planet_1. Must score 0.666667."""

import runpy

EXPECT_SCORE = 0.666667

runpy.run_path("/solution/solve.py", init_globals={'FIX': ['planet_2', 'planet_3']})
