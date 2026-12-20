"""Alternative: the reference with every placed part moved by a random rigid motion inside the placement limit
(up to 0.03 mm at any point), each turning part spun by a random angle and the tube pieces on each arm slid together a
random distance within the measured play (seeded, so the case repeats). Must pass."""

import json
import random
import runpy
from pathlib import Path

import FreeCAD as App

V = App.Vector
runpy.run_path("/solution/solve.py")
M = json.loads(Path("/solution/motions.json").read_text())
rng = random.Random(20261219)
doc = App.openDocument("/workspace/lower_legs.FCStd")
SPIN = ("joint_screw", "knee_screw", "switch_pin", "ankle_pin", "post_screw", "washer", "locknut", "tube_")


def axis_of(shape):
    face = max((f for f in shape.Faces if type(f.Surface).__name__ == "Cylinder"), key=lambda f: f.Area)
    return V(face.Surface.Center), V(face.Surface.Axis).normalize()


def unit():
    while True:
        v = V(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
        if 0.1 < v.Length <= 1:
            return v.normalize()


# The two pieces on one arm slide together, by a distance both allow.
slide = {}
for arm in "12":
    lo = max(M["play"][f"tube_long_{arm}"][0], M["play"][f"tube_short_{arm}"][0])
    hi = min(M["play"][f"tube_long_{arm}"][1], M["play"][f"tube_short_{arm}"][1])
    slide[arm] = rng.uniform(lo + 0.05, hi - 0.05)

for obj in doc.Objects:
    if obj.Name in ("base_a", "leg_b"):
        continue
    shape = obj.Shape.copy()
    if obj.Name.startswith(SPIN):
        c, a = axis_of(shape)
        shape.rotate(c, a, rng.uniform(0, 360))
    if obj.Name.startswith("tube_"):
        shape.translate(V(*M["foot_axis"]) * slide[obj.Name[-1]])
    centre = shape.CenterOfMass
    reach = max((v.Point - centre).Length for v in shape.Vertexes)
    shape.rotate(centre, unit(), (0.015 / reach) * 57.29577951308232)     # at most 0.015 mm at any point
    shape.translate(unit() * 0.015)
    obj.Shape = shape
doc.recompute()
doc.save()
print("perturbed", len(doc.Objects))
