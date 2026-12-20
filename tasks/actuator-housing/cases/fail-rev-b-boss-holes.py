"""Wrong: the boss holes as the front view still shows them (6x from 0 deg), note 7 ignored. Must fail the boss hole pattern only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "rev_b_boss_holes"})
