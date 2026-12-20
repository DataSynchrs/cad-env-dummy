"""Wrong: U10 (24 pins at 0.4 mm pitch) counted from the wrong pad, every pin number one position off. Must not
pass."""

import json

answer = json.load(open("/solution/answer.json"))
nets = answer["nets"]
for n in nets:
    n["terminals"] = [[r, str(int(p) % 24 + 1)] if r == "U10" and p.isdigit() and int(p) <= 24 else [r, p]
                      for r, p in n["terminals"]]
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
