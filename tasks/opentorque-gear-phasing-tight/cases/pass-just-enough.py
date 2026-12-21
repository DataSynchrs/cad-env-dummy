"""Alternative: every planet turned near an edge of the allowed range (0.4 degrees of play plus 0.02 on one side), the first and third one way, the second the other. Must score 1."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['spin', 'planet_1', -0.1181], ['spin', 'planet_2', 0.1057], ['spin', 'planet_3', -0.115]]})
