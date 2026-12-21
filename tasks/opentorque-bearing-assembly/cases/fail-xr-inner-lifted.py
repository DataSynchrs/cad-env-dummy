"""Wrong: the crossed-roller bearing's inner ring lifted 0.3 mm off its seat on the middle plate."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['slide_by', 'xr_inner', 0.3]]})
