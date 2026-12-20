"""Wrong: the full netlist with one identifiable pin that is in no graded group moved into the net of a board net graded
as several groups (a pin wrongly joined). Must not pass, and fails exactly one check, so it sinks
exactly one block: a stray pin is charged once per board net, not once per group of that net."""

import json

answer = json.load(open("/solution/answer.json"))
trap = json.load(open("/solution/traps.json"))["stray_pin"]
pin, into = trap["pin"], trap["into_pin"]
nets = answer["nets"]
for n in nets:
    n["terminals"] = [t for t in n["terminals"] if t != pin]
next(n for n in nets if into in n["terminals"])["terminals"].append(pin)
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
