"""Wrong: joint_screws_long (see the FAULT branch in solution/solve.py). Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "joint_screws_long"})
