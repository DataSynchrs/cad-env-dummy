"""Alternative: every gear right, each at another tooth (planets and sun by whole teeth). Must score 1."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['spin', 'planet_1', 40.0], ['spin', 'planet_2', -66.66666666666667], ['spin', 'planet_3', 13.333333333333334], ['spin', 'sun', 80.0]]})
