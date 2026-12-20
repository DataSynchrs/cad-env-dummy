"""Wrong: switch_foot_loaded (see the FAULT branch in solution/solve.py). Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "switch_foot_loaded"})
