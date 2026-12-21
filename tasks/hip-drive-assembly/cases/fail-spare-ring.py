"""Wrong: the spare ring in place of the flexion drive's thin motor-shaft ring; it is thicker than the gap. Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "spare_ring"})
