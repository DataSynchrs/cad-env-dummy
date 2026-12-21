"""Alternative: every fault fixed and reported, and every harmless difference put back to the reference placement. Must score 1."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'RESTORE': True})
