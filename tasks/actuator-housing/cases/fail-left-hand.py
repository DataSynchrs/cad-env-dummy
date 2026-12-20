"""Wrong: the left-hand part as drawn, note 6 ignored. Must fail handedness only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "left_hand"})
