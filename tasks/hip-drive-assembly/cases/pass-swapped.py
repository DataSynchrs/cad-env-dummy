"""Alternative: identical parts in each other's places, across drives too. Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "swapped"})
