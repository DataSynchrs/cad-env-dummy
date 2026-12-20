"""Wrong: values as a fit of the scan gives them (off by about 0.015), not rounded by the spec's rules. Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "raw_fit"})
