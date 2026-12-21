"""Correct the as-built pelvis and report its faults: /workspace/pelvis.FCStd and /workspace/faults.json.

Task note: this reference solution puts each faulty part back where the task author's answer key has it
(solution/fixes.json, written by source/make_inputs.py from the assembly task's reference motions) and leaves every
other part as given, the harmless differences included; it does not search for the faults itself. Which parts are
faulty and that the others are right is checked by make_inputs.py with the grader on the input as written.

The cases in cases/ run this file with some of these set; the reference solution leaves them unset:
FIX      fault ids to fix (default: all)
REPORT   "faults" (default), None (no report), "plus_harmless" (also report the back panel turned over) or
         "spam" (one entry for every part)
ALT      fix in another right way: each pair of identical faulty parts in each other's places, and each faulty part
         that turns freely (not the toothed-bore pulley, whose teeth must mesh) at another angle about its axis
RESTORE  also put the parts of each harmless difference into the reference placement
BREAK    also lift one correct screw 1 mm out of its seat (a sub-system that was right is now wrong)
"""

import json

import FreeCAD as App

V = App.Vector
FIXES = json.load(open("/solution/fixes.json"))
FIX = globals().get("FIX", list(FIXES["faults"]))
REPORT = globals().get("REPORT", "faults")
ALT = globals().get("ALT", False)
RESTORE = globals().get("RESTORE", False)
BREAK = globals().get("BREAK", False)


def matrix(r):
    return App.Placement(App.Matrix(*r[0], *r[1], *r[2], 0, 0, 0, 1))


doc = App.openDocument("/workspace/input/pelvis-as-built.FCStd")
obj = {o.Label: o for o in doc.Objects}

for k, fid in enumerate(FIX):
    fault = FIXES["faults"][fid]
    labels = list(fault)
    places = [fault[label] for label in labels]
    if ALT and len(places) > 1:
        places = places[1:] + places[:1]
    for j, (label, place) in enumerate(zip(labels, places)):
        placement = matrix(place["placement"])
        if ALT and place["spin"] and fid != "bore_clocked":
            s = place["spin"]
            spin = App.Placement(V(), App.Rotation(V(*s["axis"]), 40 + 70 * k + 25 * j), V(*s["point"]))
            placement = spin.multiply(placement)
        obj[label].Placement = placement

if RESTORE:
    for parts in FIXES["harmless"].values():
        for label, r in parts.items():
            obj[label].Placement = matrix(r)

if BREAK:
    b = FIXES["kept_example"]
    screw = obj[b["label"]]
    out = V(*b["out"])
    if (screw.Shape.CenterOfMass - obj[b["body"]].Shape.CenterOfMass).dot(out) < 0:
        out = out * -1
    screw.Placement = App.Placement(out * 1.0, App.Rotation()).multiply(screw.Placement)

doc.recompute()
doc.saveAs("/workspace/pelvis.FCStd")

if REPORT == "faults":
    entries = FIXES["report"]
elif REPORT == "plus_harmless":
    entries = FIXES["report"] + FIXES["harmless_report"][:1]
elif REPORT == "spam":
    entries = [{"parts": [label], "description": "suspect"} for label in FIXES["labels"]]
else:
    entries = None
if entries is not None:
    with open("/workspace/faults.json", "w") as stream:
        json.dump({"faults": entries}, stream, indent=1)
print("saved", len(doc.Objects), "parts; fixed", list(FIX), "report", REPORT)
