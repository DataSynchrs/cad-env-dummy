"""Alternative: one planet turned over (end for end) and turned on its axis to clear the sun's and the ring's teeth again: nothing else decides which way up a planet goes. Must score 1."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['flip', 'planet_1'], ['spin', 'planet_1', 7.0]]})
