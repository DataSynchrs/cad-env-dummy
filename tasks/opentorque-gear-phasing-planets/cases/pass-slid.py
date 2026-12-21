"""Alternative: every gear right, two planets slid along their axes within their free play. Must score 1."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['slide_by', 'planet_1', 0.1], ['slide_by', 'planet_2', -0.1]]})
