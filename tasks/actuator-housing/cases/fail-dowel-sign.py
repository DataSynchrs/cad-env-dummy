"""Wrong: dowel D2 at Y = +12, the hole table's sign dropped. Must fail the dowel positions only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "dowel_sign"})
