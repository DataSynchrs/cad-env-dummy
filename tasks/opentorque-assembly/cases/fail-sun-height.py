"""Wrong: the sun gear 0.3 mm above its stated height."""

import runpy

EXPECT_SCORE = 0.899838

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['slide_by', 'sun', 0.3]]})
