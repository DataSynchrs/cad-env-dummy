"""Wrong: a planet bearing's inner ring 0.15 mm off its pin's axis, sideways."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['move', 'pb2_inner', [0.0, 0.15, 0.0]]]})
