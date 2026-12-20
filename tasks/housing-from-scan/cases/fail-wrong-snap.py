"""Wrong: the M4 tap-drill holes in the inclined face snapped to the 0.5 grid (3.5) instead of table 1 (3.3). Must fail the sensor hole size only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "wrong_snap"})
