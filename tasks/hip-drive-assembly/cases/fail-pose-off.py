"""Wrong: the flexion structure and everything it carries 15 degrees off the stated pose about the abduction axis. Must not pass (pose)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "pose_off"})
