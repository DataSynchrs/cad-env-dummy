"""Wrong: two neighbouring fine-pitch pins of one chip, on different nets, read the other way round (their tracks
swapped). Must not pass."""

import json

answer = json.load(open("/solution/answer.json"))
a, b = json.load(open("/solution/traps.json"))["swapped_neighbours"][0]
nets = answer["nets"]
for n in nets:
    n["terminals"] = [b if t == a else a if t == b else t for t in n["terminals"]]
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
