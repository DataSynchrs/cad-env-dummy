"""Wrong: the inner spacer fills its stack, the Rev A axial play dropped. Must fail the inner spacer length only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "no_play"})
