"""Alternative: positions off by 0.001 and fitted sizes 0.0005 off the middle of their zone, inside the grader's tolerance. Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "within_tolerance"})
