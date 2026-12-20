"""Wrong: the ring groove placed 2 from the bore floor instead of the front face (detail Z). Must fail the groove position only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "groove_from_floor"})
