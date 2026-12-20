"""Wrong: Rev B assembled in a frame of its own (the seat's axis as Z) instead of the frame of the housing's file. Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "joint_frame"})
