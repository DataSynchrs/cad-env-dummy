"""Alternative: nets renamed and shuffled, pins in another order, two-pin resistors, capacitors, inductors and ferrite
beads numbered the other way round, and pins that cannot be identified in the views (the board-to-board connectors') added with
made-up numbers. Must pass (invariance)."""

import json
import random

answer = json.load(open("/solution/answer.json"))
nets = answer["nets"]
random.seed(7)
swap = {"1": "2", "2": "1"}


def two_pin(r):
    return (r[0] in "RCL" or r.startswith("FB")) and r[len(r.rstrip("0123456789")):].isdigit()


for k, n in enumerate(nets):
    n["name"] = f"N{k:03d}"
    n["terminals"] = [[r, swap[p]] if two_pin(r) and p in swap else [r, p] for r, p in n["terminals"]]
    random.shuffle(n["terminals"])
nets.sort(key=lambda n: -len(n["terminals"]))
nets[0]["terminals"] += [["J2", "A99"], ["J3", "Z01"]]
random.shuffle(nets)
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
