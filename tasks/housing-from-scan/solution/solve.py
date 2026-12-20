"""Build the right-hand housing AH-30-R from the scan of AH-30-L and the reverse-engineering spec.

The values below are the design values that source/recover.py (the task author's proof) recovers from the scan:
each fitted feature of the mesh, in the datum frame the spec defines, rounded by the spec's rules (0.5 mm,
2.5 degrees, tap drills from table 1, fits at the middle of table 2, the groove from table 3). The left-hand part
is built in the datum frame and mirrored in the plane X = 0.

The cases in cases/ run this file with FAULT set; the reference solution leaves it unset:
raw_fit (values as fitted, not rounded), left_hand, wrong_snap (an M4 tap-drill hole snapped to the 0.5 grid),
scan_pose (the part left in a pose other than the datum frame), nominal_fits, within_tolerance (pass).
"""

import math

import FreeCAD as App
import Part

V = App.Vector
FAULT = globals().get("FAULT")
NUDGE = 0.001 if FAULT == "within_tolerance" else 0.0
RAW = 0.015 if FAULT == "raw_fit" else 0.0      # typical size of a fit error on this scan


def size(nominal, upper, lower=0.0):
    if FAULT == "nominal_fits":
        return nominal
    if FAULT == "raw_fit":
        return nominal + (upper + lower) / 2 - 0.006
    return nominal + (upper + lower) / 2 + (0.0005 if FAULT == "within_tolerance" else 0.0)


TAP = {"M3": 2.5 + RAW, "M4": 3.5 if FAULT == "wrong_snap" else 3.3 - RAW}
X0, X1, YB, ZB, ZT = -40.0 - RAW, 70.0 + RAW, 36.0 + RAW, 26.0 - RAW, 38.0 + RAW
BORE, PILOT, DOWEL = size(47.0, 0.025), size(42.0, 0.039), size(4.0, 0.012)


def vertical_round(box, r):
    edges = [e for e in box.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > 1e-6]
    return box.makeFillet(r, edges)


def pocket_box(x0, y0, x1, y1, z0, z1, r=3.0):
    box = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))
    return vertical_round(box, r + RAW)


def cyl(d, z0, z1, x=0.0, y=0.0):
    return Part.makeCylinder(d / 2, z1 - z0, V(x, y, z0))


body = vertical_round(Part.makeBox(X1 - X0, 2 * YB, ZB, V(X0, -YB, 0)), 6.0)
body = body.fuse(cyl(64.0, ZB - 1, ZT))
a = math.radians(30.0)
fold = 58.0
wedge = Part.Face(Part.makePolygon([V(fold, -50, ZB), V(fold + 40 * math.cos(a), -50, ZB - 40 * math.sin(a)),
                                    V(fold + 40, -50, ZB + 40), V(fold, -50, ZB + 40), V(fold, -50, ZB)]))
body = body.cut(wedge.extrude(V(0, 100, 0)))

cuts = [cyl(BORE, 24.0, ZT + 1), cyl(30.0, -1, 24.5), cyl(PILOT, -1, 4.0)]
cuts.append(Part.makeCone(BORE / 2, BORE / 2 + 2.0, 2.0, V(0, 0, ZT - 1.0)))
cuts.append(cyl(49.5, ZT - 2.0 - 1.85, ZT - 2.0))

n, start = 8, 22.5
for k in range(n):
    t = math.radians(start + k * 360.0 / n)
    cuts.append(cyl(TAP["M3"], ZT - 6.0, ZT + 1, 28.0 * math.cos(t), 28.0 * math.sin(t)))
for k in range(4):
    t = math.radians(45.0 + 90.0 * k)
    cuts.append(cyl(TAP["M3"], -1, 8.0, 26.0 * math.cos(t), 26.0 * math.sin(t)))

HOLES = {"M1": (-30.0, 26.0), "M2": (-30.0, -26.0), "M3": (60.0, 26.0), "M4": (60.0, -26.0)}
DOWELS = {"D1": (-30.0, 0.0), "D2": (64.0, -12.0)}
for x, y in HOLES.values():
    cuts.append(cyl(5.5 + RAW, -1, ZT + 1, x + NUDGE + RAW, y - RAW))
    cuts.append(cyl(10.0, -1, 5.5, x, y))
for x, y in DOWELS.values():
    cuts.append(cyl(DOWEL, -1, 8.0, x, y))

island_face = 1.5
pocket = pocket_box(36.0 + NUDGE, -15.0, 56.0 + NUDGE, 15.0, -1, 7.0 + NUDGE).cut(cyl(10.0, island_face, 8.0, 46.0, 0.0))
cuts.append(pocket)
cuts.append(cyl(TAP["M3"], island_face - 0.5, 1.5 + 5.0, 46.0, 0.0))
cuts.append(Part.makeCylinder(3.0, 16.0, V(55.0, 0, 3.5), V(1, 0, 0)))

for y0, y1 in ((2.0, 24.0), (-24.0, -2.0)):
    cuts.append(pocket_box(36.0, y0, 54.0, y1, ZB - 6.0, ZB + 1))

third = X1 - 34.0
for x in (X0 + 18.0, X0 + 18.0 + 30.0, third):
    cuts.append(Part.makeCylinder(TAP["M3"] / 2, 7.0, V(x - NUDGE, YB + 1, 13.0 + NUDGE), V(0, -1, 0)))
cuts.append(Part.makeBox(8.0, 4.0, ZB + 2, V(10.0 - 4.0, -YB - 1, -1)))

nrm = V(math.sin(a), 0, math.cos(a))
down = V(math.cos(a), 0, -math.sin(a))
for y in (16.0, -16.0):
    entry = V(fold, y + NUDGE, ZB) + down * (6.0 + NUDGE)
    cuts.append(Part.makeCylinder(TAP["M4"] / 2, 9.0, entry + nrm * 1.0, nrm * -1))

left_hand = body.cut(cuts[0].multiFuse(cuts[1:])).removeSplitter()
shape = left_hand if FAULT == "left_hand" else left_hand.mirror(V(0, 0, 0), V(1, 0, 0))
if FAULT == "scan_pose":                        # left where the scan had it, not moved into the datum frame
    shape = shape.copy()
    shape.transformShape(App.Placement(V(140.45, 106.54, -37.80), App.Rotation(V(0.3, -0.5, 0.8), 64)).toMatrix())
assert shape.isValid() and len(shape.Solids) == 1, (shape.isValid(), len(shape.Solids))
doc = App.newDocument("Housing")
doc.addObject("Part::Feature", "AH30R").Shape = shape.Solids[0]
doc.recompute()
doc.saveAs("/workspace/housing_rh.FCStd")
print("saved", round(shape.Volume, 3), FAULT or "")
