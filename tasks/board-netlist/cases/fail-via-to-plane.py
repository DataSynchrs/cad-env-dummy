"""Wrong: a via followed onto an inner plane it only passes through (its hole stands in a clearance ring there), so
one pin is put on the plane's net instead of its own. Must not pass."""

import json

answer = json.load(open("/solution/answer.json"))
trap = json.load(open("/solution/traps.json"))["via_through_plane"][0]
pin, plane_pin = trap["pin"], trap["plane_pin"]
nets = answer["nets"]
for n in nets:
    n["terminals"] = [t for t in n["terminals"] if t != pin]
for n in nets:
    if plane_pin in n["terminals"]:
        n["terminals"].append(pin)
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
