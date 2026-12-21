"""Wrong: the carrier with everything it carries 10 degrees off the stated pose about the Z axis (the planets turned on their axes to clear the housing's teeth again)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={'OPS': [['orbit', 10.0]]})
