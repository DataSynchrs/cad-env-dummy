"""Wrong: the left-hand part as scanned, not its mirror image. Must fail handedness only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "left_hand"})
