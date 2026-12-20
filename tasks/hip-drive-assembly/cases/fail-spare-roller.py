"""Wrong: the larger spare roller in place of one of the flexion drive's rollers; it presses into the belt. Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "spare_roller"})
