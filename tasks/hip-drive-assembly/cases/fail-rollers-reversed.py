"""Wrong: the flexion drive's two tensioner rollers end for end, their lips away from their bearings. Must not pass (second stage)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "rollers_reversed"})
