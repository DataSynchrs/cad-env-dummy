"""Wrong: the carrier's output plate 0.3 mm off its axis, sideways: its holes off the pins' axes."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['move', 'carrier_a', [0.3, 0.0, 0.0]]]})
