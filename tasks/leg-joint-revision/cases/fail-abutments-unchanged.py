"""Wrong: the shoulders and spacer abutment diameters left at the 6001's d_a and D_a (rules 1 and 2 ignored). Must fail the four abutment checks only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "abutments_unchanged"})
