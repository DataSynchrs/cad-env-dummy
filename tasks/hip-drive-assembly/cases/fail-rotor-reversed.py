"""Wrong: the left abduction drive's rotor end for end, its bell running into the stator. Must not pass (motor stage)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "rotor_reversed"})
