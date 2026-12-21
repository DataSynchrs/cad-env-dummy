"""Wrong: two balls of one bearing pushed into each other round the raceway (each on its raceway, so only the overlap check fails)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['crowd', 2]]})
