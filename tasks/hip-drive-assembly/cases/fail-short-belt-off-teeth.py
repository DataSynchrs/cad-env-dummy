"""Wrong: a drive's toothed-bore pulley and short belt each within its own free play but apart (the drive where they can be furthest apart), so the belt runs off the pulley's teeth. Must not pass (first stage, through the ride check only)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "short_belt_off_teeth"})
