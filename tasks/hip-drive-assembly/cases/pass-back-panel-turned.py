"""Alternative: the back panel turned over about its mid-plane; every hole lines up and it touches the same parts, only its pockets (which nothing of this set fills) face the other way. Must pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "back_turned"})
