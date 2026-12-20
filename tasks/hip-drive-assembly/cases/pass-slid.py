"""Alternative: sliding parts within their free play (stator bearings, output pulleys, toothed-bore pulleys with their short belts, long belts), every belt still on its teeth. Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "slid"})
