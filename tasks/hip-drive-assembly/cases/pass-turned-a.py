"""Alternative: every part that may sit another way (end for end, a stator a quarter turn, a bolted pulley on another bolt pair) turned that way, first option. Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "turned:0"})
