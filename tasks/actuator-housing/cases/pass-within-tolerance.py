"""Alternative: positions and plain sizes off by 0.05 (inside the drawing's ±0.1) and toleranced sizes 0.001 off the middle of their zone. Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "within_tolerance"})
