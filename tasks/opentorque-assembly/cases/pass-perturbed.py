"""Alternative: every placed part moved by 0.02 mm and turned by 0.005 degrees, well within the limit, the gears kept clear of each other. Must score 1."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['perturb']]})
