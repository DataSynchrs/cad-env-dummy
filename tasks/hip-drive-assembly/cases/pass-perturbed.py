"""Alternative: every part moved 0.04 mm and turned 0.01 degree in random directions (within the 0.1 mm limit). Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "perturbed", "SEED": 7})
