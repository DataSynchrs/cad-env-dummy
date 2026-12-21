"""Wrong: one ball 0.3 mm out of its raceway (towards the bearing's axis), into the inner ring. Costs that bearing's sub-system."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['move_radial', 'pb1_ball_01', -0.3]]})
