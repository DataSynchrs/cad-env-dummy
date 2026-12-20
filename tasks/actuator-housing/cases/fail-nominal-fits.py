"""Wrong: toleranced sizes at their nominal size, not the middle of the zone (note 4, table 2). Must fail the bearing bore, pilot and dowel sizes only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "nominal_fits"})
