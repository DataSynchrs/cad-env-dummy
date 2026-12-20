"""Alternative: swapped_spun (see the FAULT branch in solution/solve.py). Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "swapped_spun"})
