"""Wrong: every planet turned back, the sun left as given: its teeth still clash with the planets'. Must score 0."""

import runpy

EXPECT_SCORE = 0

runpy.run_path("/solution/solve.py", init_globals={'FIX': ['planet_1', 'planet_2', 'planet_3']})
