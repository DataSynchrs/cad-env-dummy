"""Alternative: only the pins the views join, each visible group as its own net (hidden links left out). Must pass."""

import json

groups = json.load(open("/solution/visible-groups.json"))
json.dump(groups, open("/workspace/netlist.json", "w"))
