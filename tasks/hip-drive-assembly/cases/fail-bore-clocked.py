"""Wrong: the flexion drive's toothed-bore pulley turned 15 degrees on its axis, its bore teeth into its shaft pulley's teeth. Must not pass, and must fail only that pulley's check and so only that drive's first belt stage."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "bore_clocked"})
