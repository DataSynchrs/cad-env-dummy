"""Wrong: pocket corners left sharp, note 3 ignored. Must fail the pocket corner radii only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "sharp_pockets"})
