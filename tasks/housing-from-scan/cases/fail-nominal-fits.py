"""Wrong: fitted holes at their nominal size, not the middle of the zone (rule 4, table 2). Must fail the bore, pilot and dowel sizes only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "nominal_fits"})
