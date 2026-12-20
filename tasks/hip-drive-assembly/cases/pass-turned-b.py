"""Alternative: as pass-turned-a with each part's second option where it has one. Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "turned:1"})
