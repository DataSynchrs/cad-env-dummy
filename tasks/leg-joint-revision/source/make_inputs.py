"""Write the knee joint's inputs from joint.py (runs in FreeCAD via cad-run; called by make_task.py).

Agent inputs (to /out/agent): parts/part_NN.step, the twelve Rev A part instances under neutral names in a
shuffled order, each moved to its own arbitrary pose (not assembled); library/bearing_6201.step at its own
origin; standards/bearings.txt and standards/fits.txt written from the tables in joint.py.
Grader references (to /out/grader): the Rev A parts in the canonical frame under their role names, the library
bearing, and expected.json (Rev B values, the name -> role map and the housing's pose).
No drawing and no parts list: the agent identifies the parts from their geometry.
"""

import json
import math
import os
import random
import sys

import FreeCAD as App

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import joint  # noqa: E402

V = App.Vector
OUT = "/out"
rng = random.Random(4711)
for sub in ("agent/parts", "agent/library", "agent/standards", "grader/parts", "grader/library"):
    os.makedirs(os.path.join(OUT, sub), exist_ok=True)


def fmt(v):
    return f"{v:g}"


def pose():
    """A random rigid motion as a FreeCAD Placement (rotation about a random axis, then a translation)."""
    while True:
        a = [rng.uniform(-1, 1) for _ in range(3)]
        if 0.2 < math.sqrt(sum(c * c for c in a)) <= 1:
            break
    return App.Placement(V(*[rng.uniform(-120, 120) for _ in range(3)]), App.Rotation(V(*a), rng.uniform(30, 330)))


A = joint.parts("A")
roles = list(A)
order = roles[:]
rng.shuffle(order)
names, poses = {}, {}
for k, role in enumerate(order, 1):
    stem = f"part_{k:02d}"
    names[stem] = role
    pl = pose()
    poses[stem] = pl
    moved = A[role].copy()
    moved.transformShape(pl.toMatrix())
    moved.exportStep(os.path.join(OUT, "agent", "parts", f"{stem}.step"))
    A[role].exportStep(os.path.join(OUT, "grader", "parts", f"{role}.step"))
lib = joint.library_bearing()
lib.exportStep(os.path.join(OUT, "agent", "library", f"bearing_{joint.NEW}.step"))
lib.exportStep(os.path.join(OUT, "grader", "library", f"bearing_{joint.NEW}.step"))

rows = "\n".join(f"{k:<7}| {fmt(d):<4} | {fmt(D):<4} | {fmt(B):<4} | {fmt(r):<6} | {fmt(da):<8} | {fmt(Da)}"
                 for k, (d, D, B, r, da, Da) in joint.BEARINGS.items())
open(os.path.join(OUT, "agent", "standards", "bearings.txt"), "w").write(f"""HOUSE STANDARD - DEEP GROOVE BALL BEARINGS: CATALOGUE EXTRACT AND MOUNTING RULES (all sizes in mm)

Bearing| d    | D    | B    | r_s    | d_a min  | D_a max
-------+------+------+------+--------+----------+--------
{rows}

d bore, D outside diameter, B width, r_s edge chamfer (the library models are one solid ring with a 45-degree
chamfer r_s on each of their four edges), d_a min smallest abutment diameter on the shaft side, D_a max largest
abutment diameter on the housing side.

Mounting rules
1. A shaft shoulder, or an inner spacer, that abuts a bearing's inner ring: its outside diameter is the bearing's
   d_a min.
2. A housing shoulder, or an outer spacer, that abuts a bearing's outer ring: its bore is the bearing's D_a max.
3. A cover that clamps an outer ring: its bore is at most D_a max (so that it reaches the outer ring) and at least
   d_a min + 4 (so that it clears the inner ring and a circlip). A cover bore inside these limits stays as it is.
4. Bearing seats, and the parts that fit on or in them, are made to the fit classes of standards/fits.txt; the
   class stays the same when the size changes.
""")

ranges = list(next(iter(joint.FITS.values())).keys())
head = " | ".join(f"over {a} to {b}".ljust(17) for a, b in ranges)
lines = []
for fit, table in joint.FITS.items():
    cells = " | ".join(f"{t[1]:+.3f} / {t[0]:+.3f}".replace("+0.000", "0").ljust(17) for t in table.values())
    lines.append(f"{fit:<5} | {cells}")
open(os.path.join(OUT, "agent", "standards", "fits.txt"), "w").write(f"""HOUSE STANDARD - FITS IN BEARING ARRANGEMENTS (mm)

Fit classes by role
- Bearing seat in a housing (takes a bearing's outer ring):           H7
- Shaft journal (takes a bearing's inner ring):                       k5
- Outer spacer, outside diameter (slides in the bearing seat):        g6
- Inner spacer, bore (slides on the shaft journal):                   F7
- Cover spigot, outside diameter (centres the cover in the seat):     g6

ISO 286 limit deviations (upper / lower deviation from the nominal size; size range over the first value, up to
and including the second)

Fit   | {head}
------+-{'-+-'.join('-' * 17 for _ in ranges)}
{chr(10).join(lines)}

Modelling rule: every toleranced size is modelled at the middle of its tolerance zone; every other size is a
multiple of 0.1 mm.
""")

L = joint.layout("B")
hp = poses[next(s for s, r in names.items() if r == "housing")]
expected = {
    "names": names, "housing_pose": {"matrix": list(hp.toMatrix().A)},
    "housing_bore": L["housing_bore"], "housing_land": L["housing_land"], "seat_z": joint.HOUSING["seat_z"],
    "housing_z1": joint.HOUSING["z1"], "shaft_shoulder": L["shaft_shoulder"], "shoulder_z": [joint.SHAFT["flange_z"][1], joint.HOUSING["seat_z"]],
    "bearing": list(L["bearing"]), "bearing_a_z": L["bearing_a_z"], "bearing_b_z": L["bearing_b_z"],
    "outer_spacer": L["outer_spacer"], "inner_spacer": L["inner_spacer"], "play": joint.PLAY,
    "cover_spigot": L["cover_spigot"], "spigot_z": [joint.HOUSING["z1"] - joint.COVER["spigot_h"], joint.HOUSING["z1"]],
    "rev_a": {"cover_spigot": joint.layout("A")["cover_spigot"]},
}
json.dump(expected, open(os.path.join(OUT, "grader", "expected.json"), "w"), indent=1)
print("inputs written:", len(names), "parts")
