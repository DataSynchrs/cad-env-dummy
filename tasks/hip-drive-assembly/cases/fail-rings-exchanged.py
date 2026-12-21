"""Wrong: the two abduction drives' thin motor-shaft rings in each other's places; one leaves a gap, the other is pressed into its neighbours. Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "rings_exchanged"})
