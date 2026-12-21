"""Wrong: one planet turned 6 degrees about its axis, its teeth into the sun's and the ring's. Costs that planet's sub-system only."""

import runpy

EXPECT_SCORE = 0.789474

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['spin', 'planet_2', 6.0]]})
