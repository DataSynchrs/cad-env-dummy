"""Wrong: the part left in an arbitrary pose instead of the spec's datum frame. Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "scan_pose"})
