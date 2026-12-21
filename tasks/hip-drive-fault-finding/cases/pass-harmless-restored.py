"""Alternative: every fault fixed and reported, and the parts of the three harmless differences also put back into the reference placement (not needed, but not wrong). Must score 1."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"RESTORE": True})
