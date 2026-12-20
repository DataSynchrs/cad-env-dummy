"""Wrong: the left abduction drive's motor pulley 0.2 mm along its shaft, the short belt following it and still on both pulleys' teeth. Must not pass, and must fail only the motor pulley's check and so only that drive's first belt stage."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "pulley_shifted"})
