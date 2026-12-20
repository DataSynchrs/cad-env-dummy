"""Wrong: tapped holes at the thread's major diameter instead of the tap drill (note 5, table 3). Must fail the tapped-hole size checks only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "tap_major"})
