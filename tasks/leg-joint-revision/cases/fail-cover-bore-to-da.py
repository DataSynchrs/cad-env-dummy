"""Wrong: the cover bore opened to D_a max although rule 3 keeps it. Must fail the cover's untouched features only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "cover_bore_to_da"})
