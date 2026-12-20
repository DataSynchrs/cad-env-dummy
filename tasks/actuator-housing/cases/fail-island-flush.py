"""Wrong: the island face flush with datum A instead of 1.5 below it. Must fail the island only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "island_flush"})
