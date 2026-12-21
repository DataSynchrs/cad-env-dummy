"""Reference solution (and driver for the wrong and alternative answers in cases/) for an OpenTorque task.

Task note: this reference solution does not search for anything. It places each part by the rigid motion the task
author measured from the corrected solved pose (solution/motions.json, written by sources/opentorque/make_tasks.py
in the repository): for an assembly task, each supplied file to each copy's place; for a fault-finding or
gear-phasing task, each faulty or turned part back to its place, every other part left as given. That every
placement follows from the geometry and the instruction, which other placements are equally right, and that every
fault shows as an overlap in the given document, is worked out and checked by make_tasks.py with the grader, and
checked again by the cases in cases/.

The cases run this file with some of these set; the reference solution leaves them unset:
OPS      changes applied after the reference placement, each a list: ["spin", part, deg], ["flip", part],
         ["slide_by", part, mm], ["move", part, [x, y, z]], ["move_radial", ball, mm], ["orbit", deg],
         ["crowd", n], ["respin"], ["turn_all"], ["slide_all"], ["perturb"]
FIX      fault-finding and phasing: the faults to put right (default: all)
REPORT   fault-finding: "faults" (default), None (no report), "fixed" (only the faults in FIX), "plus_harmless"
         (also one harmless difference) or "spam" (one entry for every part)
ALT      fault-finding: put each fault right in another right way (turned or spun as the part allows)
RESTORE  fault-finding: also put each harmless difference back to the reference placement
BREAK    fault-finding: also push one correct pin 0.5 mm into the end plate (a right sub-system made wrong)
"""

import json
import random

import FreeCAD as App
import Part

V = App.Vector
DATA = json.load(open("/solution/motions.json"))
P = DATA["parts"]
OPS = globals().get("OPS", [])
FIX = globals().get("FIX")
REPORT = globals().get("REPORT", "faults")
ALT = globals().get("ALT", False)
RESTORE = globals().get("RESTORE", False)
BREAK = globals().get("BREAK", False)
OUT = "/workspace/actuator.FCStd"
rng = random.Random(7)


def matrix(r):
    return App.Placement(App.Matrix(*r[0], *r[1], *r[2], 0, 0, 0, 1))


_files = {}


def read(file):
    if file not in _files:
        _files[file] = Part.read("/workspace/input/parts/" + file).Solids[0]
    return _files[file].copy()


# ---- the parts as given (doc families) or as supplied (assembly), every part a shape with its placement
fixed_shapes = {}
if "input" in DATA:
    doc = App.openDocument(DATA["input"])
    obj = {o.Label: o for o in doc.Objects}
    shapes = {n: obj[p["label"]].Shape.copy() for n, p in P.items()}
    faults = DATA["faults"]
    for fid in (list(faults) if FIX is None else FIX):
        for k, (n, r) in enumerate(faults[fid].items()):
            shapes[n].Placement = matrix(r)
            if ALT:
                if n in ("sun",) or n.startswith("planet_"):
                    turn = (DATA["sun_tooth_deg"] if n == "sun" else DATA["tooth_deg"]) * (2 + k)
                    shapes[n].rotate(V(*P[n]["spin"]["point"]), V(0, 0, 1), turn)
                elif P[n].get("spin"):            # a ball only a little round its raceway, clear of the next
                    turn = 1.0 if P[n]["kind"] == "ball" else 37.0 + 11 * k
                    shapes[n].rotate(V(*P[n]["spin"]["point"]), V(0, 0, 1), turn)
                elif P[n].get("turns"):
                    t = P[n]["turns"][0]
                    shapes[n].rotate(V(*t["point"]), V(*t["axis"]), t["angle"])
    if RESTORE:
        for parts in DATA.get("harmless", {}).values():
            for n, r in parts.items():
                shapes[n].Placement = matrix(r)
    if BREAK:
        shapes["pin_1"].translate(V(0, 0, -0.5) if shapes["pin_1"].CenterOfMass.z > 0 else V(0, 0, 0.5))
else:
    for n, p in P.items():
        shapes_ = read(p["file"])
        shapes_.Placement = matrix(p["rows"]).multiply(shapes_.Placement)
        P[n]["shape"] = shapes_
    shapes = {n: p.pop("shape") for n, p in P.items()}
    fixed = App.openDocument(DATA["fixed_doc"])
    fixed_shapes = {o.Label: o.Shape.copy() for o in fixed.Objects if hasattr(o, "Shape")}


def overlap(a, b):
    return a.common(b).Volume if a.BoundBox.intersect(b.BoundBox) else 0.0


def spin(n, deg):
    p = P[n]["spin"]["point"] if P[n].get("spin") else [0.0, 0.0, 0.0]
    shapes[n].rotate(V(p[0], p[1], 0), V(0, 0, 1), deg)


def flip(n):
    p = P[n]["spin"]["point"] if P[n].get("spin") else [0.0, 0.0, 0.0]
    shapes[n].rotate(V(p[0], p[1], shapes[n].CenterOfMass.z), V(1, 0, 0), 180)


def planets_on(k):
    return [n for n in P if n == f"planet_{k}" or n == f"pin_{k}" or n.startswith(f"pb{k}_")]


for op in OPS:
    kind = op[0]
    if kind == "spin":
        spin(op[1], op[2])
    elif kind == "flip":
        flip(op[1])
    elif kind == "slide_by":
        shapes[op[1]].translate(V(0, 0, op[2]))
    elif kind == "move":
        shapes[op[1]].translate(V(*op[2]))
    elif kind == "move_radial":
        p = P[op[1]]["spin"]["point"]
        c = shapes[op[1]].CenterOfMass
        d = V(c.x - p[0], c.y - p[1], 0)
        d.normalize()
        shapes[op[1]].translate(d * op[2])
    elif kind == "orbit":
        for n in P:
            if n.startswith(("carrier_", "pin_", "pb", "planet_")):
                shapes[n].rotate(V(0, 0, 0), V(0, 0, 1), op[1])
    elif kind == "crowd":
        for k in range(1, 4):
            if f"pb{k}_ball_02" in P:
                spin(f"pb{k}_ball_02", -25.0)
                break
    elif kind == "respin":
        balls = {}
        for n, p in P.items():
            if not p.get("spin"):
                continue
            if p["kind"] == "planet":
                spin(n, DATA["tooth_deg"] * rng.randint(1, 26))
            elif p["kind"] == "sun":
                spin(n, DATA["sun_tooth_deg"] * rng.randint(1, 8))
            elif p["kind"] == "ball":
                balls.setdefault(n[:3], rng.uniform(-14, 14))
                spin(n, balls[n[:3]])
            else:
                spin(n, rng.uniform(5, 355))
    elif kind == "turn_all":
        for n, p in P.items():
            if p["kind"] == "planet":           # gears: see the case that turns a planet over
                continue
            for t in p.get("turns", [])[:1]:
                shapes[n].rotate(V(*t["point"]), V(*t["axis"]), t["angle"])
    elif kind == "slide_all":
        for n, p in P.items():
            play = p.get("play")
            if not play or p["kind"] == "ball":
                continue
            if p["kind"] in ("pb_outer",):
                continue
            d = 0.9 * play["max"] if play["max"] >= -play["min"] else 0.9 * play["min"]
            shapes[n].translate(V(0, 0, d))
    elif kind == "perturb":
        for n in P:
            d = V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
            d.normalize()
            a = V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
            a.normalize()
            shapes[n].translate(d * 0.015)
            shapes[n].rotate(shapes[n].CenterOfMass, a, 0.005)
    else:
        raise ValueError(op)

# ---- write the answer
if "input" in DATA:
    for n, p in P.items():
        obj[p["label"]].Placement = shapes[n].Placement
    doc.recompute()
    doc.saveAs(OUT)
else:
    out = App.newDocument("Actuator")
    for label, s in fixed_shapes.items():
        out.addObject("Part::Feature", label.replace("-", "_")).Shape = s
    for n, s in shapes.items():
        out.addObject("Part::Feature", n).Shape = s
    out.recompute()
    out.saveAs(OUT)

if "report" in DATA:
    fixed_ids = list(DATA["faults"]) if FIX is None else FIX
    if REPORT == "faults":
        entries = DATA["report"]
    elif REPORT == "fixed":
        entries = [e for fid, e in zip(DATA["faults"], DATA["report"]) if fid in fixed_ids]
    elif REPORT == "plus_harmless":
        entries = DATA["report"] + DATA["harmless_report"][:1]
    elif REPORT == "spam":
        entries = [{"parts": [p["label"]], "description": "suspect"} for p in P.values()]
    else:
        entries = None
    if entries is not None:
        with open("/workspace/faults.json", "w") as stream:
            json.dump({"faults": entries}, stream, indent=1)
print("saved", OUT, "ops", OPS)
