"""Wrong: the 6001 bearings left in place while the other parts are revised. Must fail the two bearing checks only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "old_bearings"})
