"""Alternative: the two bearings and the four screws given each other's places (identical instances in another order). Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "swap_instances"})
