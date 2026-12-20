"""Wrong: ankle_pin_off_centre (see the FAULT branch in solution/solve.py). Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "ankle_pin_off_centre"})
