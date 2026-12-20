"""Wrong: the third top hole's 34 read as chained from the second hole instead of from the right end. Must fail the top hole positions only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "chain_from_left"})
