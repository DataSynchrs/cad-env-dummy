"""Wrong: knee_screws_proud (see the FAULT branch in solution/solve.py). Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "knee_screws_proud"})
