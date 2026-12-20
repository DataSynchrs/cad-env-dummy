"""Wrong: the outer spacer keeps its Rev A length, so the outer stack no longer closes and it runs into bearing B. Must not pass."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "outer_spacer_rev_a_length"})
