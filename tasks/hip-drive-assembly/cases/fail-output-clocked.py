"""Wrong: the left abduction drive's output pulley turned 20 degrees on its axis, its bolt holes off the joint bolts. Must not pass (output stage)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "output_clocked"})
