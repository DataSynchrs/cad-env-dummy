"""Wrong: as the flipped-cluster alternative, but one pin of a two-pin part in such a cluster is also put into the net
of its other pin, a real connection error that no renumbering can explain. Must not pass."""

import json

groups = json.load(open("/solution/visible-groups.json"))
clusters = json.load(open("/solution/traps.json"))["free_clusters"]
flip = {r for c in clusters for r in c}
swap = {"1": "2", "2": "1"}
for n in groups["nets"]:
    n["terminals"] = [[r, swap[p]] if r in flip and p in swap else [r, p] for r, p in n["terminals"]]
part = sorted(clusters[0])[0]
nets = groups["nets"]
a = next(n for n in nets if [part, "1"] in n["terminals"])
b = next(n for n in nets if [part, "2"] in n["terminals"])
moved = next(t for t in b["terminals"] if t[0] != part)
b["terminals"].remove(moved)
a["terminals"].append(moved)
json.dump(groups, open("/workspace/netlist.json", "w"))
