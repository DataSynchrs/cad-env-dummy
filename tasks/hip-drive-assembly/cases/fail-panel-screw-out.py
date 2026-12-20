"""Wrong: a single small part off: one of the three screws that hold the right abduction drive's housing to the back panel 1 mm out of its seat, everything else right. Must not pass, and must cost only that housing's sub-system (one screw sinks it)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "panel_screw_out"})
