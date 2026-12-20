"""Wrong: the cover left as Rev A, its spigot no longer a g6 fit in the new seat. Must fail the cover spigot only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "cover_unchanged"})
