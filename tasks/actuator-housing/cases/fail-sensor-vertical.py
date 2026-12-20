"""Wrong: the sensor holes drilled along -Z from their points on the inclined face, not normal to it. Must fail the sensor hole axis only."""

import runpy

runpy.run_path("/solution/solve.py", init_globals={"FAULT": "sensor_vertical"})
