"""Alternative: every part that nothing holds along its axis slid most of the way to one end of its free play (pins, planet gears, shields). Must score 1."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['slide_all']]})
