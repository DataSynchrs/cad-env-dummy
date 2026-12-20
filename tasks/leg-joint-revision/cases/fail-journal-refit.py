"""Wrong: the shaft's journals changed although the 6201 bore is the same (shaft modified beyond its shoulder). Must fail the shaft's untouched features only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "journal_refit"})
