"""Wrong: the bore's entry chamfer from detail Z left out. Must fail the chamfer only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "no_chamfer"})
