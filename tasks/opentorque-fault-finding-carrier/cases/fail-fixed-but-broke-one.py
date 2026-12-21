"""Wrong: every fault fixed and reported, but a correct sub-system broken (a pin pushed 0.5 mm past the bottom of its hole, into the end plate). Must score 0.8 * (n - 1) / n + 0.2."""

import runpy

EXPECT_SCORE = 0.8

runpy.run_path("/solution/solve.py", init_globals={'BREAK': True})
