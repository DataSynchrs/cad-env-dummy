"""Alternative: tubes_rearranged (see the FAULT branch in solution/solve.py). Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "tubes_rearranged"})
