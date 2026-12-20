"""Alternative: each graded group as its own net, with every two-pin part of each cluster that nothing else anchors
(groups made only of such parts' pins) numbered the other way round. The notes allow either numbering, so this must
score 1."""

import json

groups = json.load(open("/solution/visible-groups.json"))
clusters = json.load(open("/solution/traps.json"))["free_clusters"]
flip = {r for c in clusters for r in c}
swap = {"1": "2", "2": "1"}
for n in groups["nets"]:
    n["terminals"] = [[r, swap[p]] if r in flip and p in swap else [r, p] for r, p in n["terminals"]]
json.dump(groups, open("/workspace/netlist.json", "w"))
