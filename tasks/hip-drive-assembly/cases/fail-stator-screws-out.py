"""Wrong: one mistake repeated in all three drives (every stator screw 1 mm out of its seat). Must not pass, and must cost only the three motor sub-systems and the overlap check (each drive's one raised screw head reaches into its encoder module)."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "stator_screws_out"})
