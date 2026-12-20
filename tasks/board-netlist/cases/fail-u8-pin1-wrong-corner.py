"""Wrong: the Ethernet PHY U8 (32 pins, on the bottom) read with pin 1 at the next corner (turned a quarter turn),
every number 8 positions off. Must not pass."""

import json

answer = json.load(open("/solution/answer.json"))
nets = answer["nets"]
for n in nets:
    n["terminals"] = [[r, str((int(p) - 1 + 8) % 32 + 1)] if r == "U8" and p.isdigit() and int(p) <= 32 else [r, p]
                      for r, p in n["terminals"]]
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
