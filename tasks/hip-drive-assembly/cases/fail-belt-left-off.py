"""Wrong: the left abduction drive's motor pulley 0.2 mm along its shaft and the short belt slid the other way, within its own play but off the moved pulley's teeth. Must not pass (the motor pulley and the belt ride)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "belt_left_off"})
