"""Wrong: one planet turned just past the edge of its clear range (1.03 degrees), its teeth overlapping a mate's by a sliver. Costs that planet's sub-system only."""

import runpy

EXPECT_SCORE = 0.789474

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['spin', 'planet_2', 1.03]]})
