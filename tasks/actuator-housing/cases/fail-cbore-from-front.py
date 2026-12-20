"""Wrong: the mounting-hole counterbores from the front instead of from datum A. Must fail the counterbores only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "cbore_from_front"})
