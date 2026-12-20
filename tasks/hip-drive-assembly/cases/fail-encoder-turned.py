"""Wrong: the right abduction drive's encoder module the other way its two holes fit, off the code wheel. Must not pass (encoder stage)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "encoder_turned"})
