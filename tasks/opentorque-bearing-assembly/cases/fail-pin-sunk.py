"""Wrong: one pin pushed 0.5 mm into the end plate (past the bottom of its blind hole)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['slide_by', 'pin_1', -0.5]]})
