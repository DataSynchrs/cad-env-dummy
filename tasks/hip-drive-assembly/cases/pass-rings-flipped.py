"""Alternative: every plain spacer ring (the one behind each stator bearing) turned end for end, and so at another angle about its axis. Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "rings_flipped"})
