"""Wrong: the new seat, outer spacer and spigot sizes made with Rev A's deviations (the 18-30 range) instead of those of the 30-50 range. Must fail the three fit sizes only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "same_offsets"})
