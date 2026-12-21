"""Wrong: the right abduction drive's motor-shaft hub ring between the code-wheel hub and the motor pulley, with the hub and code wheel moved back onto the shaft's end bearing. The ring cannot sit there: its rim and skirt reach into the hub's socket. Must not pass, and must fail that drive's encoder."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "ring_wrong_side"})
