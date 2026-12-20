"""Build the right-hand actuator housing AH-30-R from the drawing set AH-30-L (three sheets).

The drawing is an image, so the values are entered here as read from it, each with where it is read (sheet,
view, note or table). The left-hand part is built in the drawing's frame and mirrored in the plane X = 0
(note 6). Sheet 1 = front, top and right side views and notes; sheet 2 = back view, section A-A, details Y and Z;
sheet 3 = hole table, tables 2 and 3, revisions, view E.

- Block 110 (front view) x 72 (front view) x 26 (top view, from datum A); left end 40 left of datum B (front
  view); four outside corners R6 (note 3). Boss Ø64 (section A-A), front face 38 from A (top view, section A-A).
- Bearing bore Ø47 H7 (section A-A), 14 deep from the boss face (section A-A); Table 2: +0.025/0, modelled at
  the middle (note 4): Ø47.0125. Groove Ø49.5, 1.85 wide, 2 from the front face; entry chamfer 0.8 x 45 (detail
  Z). Through bore Ø30 (section A-A). Motor pilot Ø42 H8 x 4 deep (back view, section A-A); Table 2 +0.039/0:
  Ø42.0195.
- Boss holes: note 7 (rev C) replaces the front view's 6x at 0 deg: 8x M3 x 6 deep on PCD 56, first at 22.5 deg
  from +X. M3 tap drill Ø2.5 (table 3, note 5).
- Back holes 4x M3 x 8 deep on PCD 52, first at 45 deg from the X axis, equally spaced (back view).
- Mounting holes M1-M4 and dowels D1, D2: hole table (sheet 3) coordinates; Ø5.5 thru, c'bore Ø10 x 5.5 from A;
  dowels Ø4 H7 x 8 from A, Table 2 +0.012/0: Ø4.006.
- Back pocket 20 x 30 x 7 deep, centre 46 from B on the X axis, on the +X side of the part (the back view shows it
  on the left because that view looks along +Z); inside corners R3 (note 3). Island Ø10, face 1.5 below A, with
  M3 x 5 deep from the island face (back view, detail Y). Side port Ø6 thru into the pocket, on the X axis, 3.5
  from A (right side view).
- Inclined face: fold 12 from the right end on the front face of the block, 30 deg to that face (top view);
  2x M4 x 8 deep normal to it, 32 apart about the X axis, 6 from the fold measured on the face (view E).
- Front pockets 2x 18 x 22 x 6 deep from the block's front face, left edge 36 from B, a 4 wide rib on the X axis
  between them (front view), corners R3 (note 3).
- Top face holes 3x M3 x 6 deep, 13 from A (top view); X: 18 from the left end, then 30 (chained), the third 34
  from the right end.
- Keyway 8 wide x 3 deep, full length, centred 10 right of B on the bottom face (front view).

The cases in cases/ run this file with FAULT set; the reference solution leaves it unset.
"""

import math

import FreeCAD as App
import Part

V = App.Vector
FAULT = globals().get("FAULT")
NUDGE = 0.05 if FAULT == "within_tolerance" else 0.0


def size(nominal, upper, lower=0.0):
    if FAULT == "nominal_fits":
        return nominal
    return nominal + (upper + lower) / 2 + (0.001 if FAULT == "within_tolerance" else 0.0)


TAP = {"M3": 3.0 if FAULT == "tap_major" else 2.5, "M4": 4.0 if FAULT == "tap_major" else 3.3}
X0, X1, YB, ZB, ZT = -40.0, 70.0, 36.0, 26.0, 38.0
BORE, PILOT, DOWEL = size(47.0, 0.025), size(42.0, 0.039), size(4.0, 0.012)


def vertical_round(box, r):
    edges = [e for e in box.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > 1e-6]
    return box.makeFillet(r, edges)


def pocket_box(x0, y0, x1, y1, z0, z1, r=3.0):
    box = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))
    return box if FAULT == "sharp_pockets" else vertical_round(box, r)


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
if FAULT != "no_chamfer":
    cuts.append(Part.makeCone(BORE / 2, BORE / 2 + 1.8, 1.8, V(0, 0, ZT - 0.8)))
g_top = 26.0 if FAULT == "groove_from_floor" else ZT - 2.0
g_bot = g_top + 1.85 if FAULT == "groove_from_floor" else g_top - 1.85
cuts.append(cyl(49.5, min(g_top, g_bot), max(g_top, g_bot)))

n, start = (6, 0.0) if FAULT == "rev_b_boss_holes" else (8, 22.5)
for k in range(n):
    t = math.radians(start + k * 360.0 / n)
    cuts.append(cyl(TAP["M3"], ZT - 6.0, ZT + 1, 28.0 * math.cos(t), 28.0 * math.sin(t)))
for k in range(4):
    t = math.radians(45.0 + 90.0 * k)
    cuts.append(cyl(TAP["M3"], -1, 8.0, 26.0 * math.cos(t), 26.0 * math.sin(t)))

HOLES = {"M1": (-30.0, 26.0), "M2": (-30.0, -26.0), "M3": (60.0, 26.0), "M4": (60.0, -26.0)}
DOWELS = {"D1": (-30.0, 0.0), "D2": (64.0, 12.0 if FAULT == "dowel_sign" else -12.0)}
for x, y in HOLES.values():
    cuts.append(cyl(5.5, -1, ZT + 1, x + NUDGE, y))
    if FAULT == "cbore_from_front":
        cuts.append(cyl(10.0, ZB - 5.5, ZB + 1, x, y))
    else:
        cuts.append(cyl(10.0, -1, 5.5, x, y))
for x, y in DOWELS.values():
    cuts.append(cyl(DOWEL, -1, 8.0, x, y))

island_face = 0.0 if FAULT == "island_flush" else 1.5
pocket = pocket_box(36.0 + NUDGE, -15.0, 56.0 + NUDGE, 15.0, -1, 7.0 + NUDGE).cut(cyl(10.0, island_face, 8.0, 46.0, 0.0))
cuts.append(pocket)
cuts.append(cyl(TAP["M3"], island_face - 0.5, 1.5 + 5.0, 46.0, 0.0))
cuts.append(Part.makeCylinder(3.0, 16.0, V(55.0, 0, 3.5), V(1, 0, 0)))

for y0, y1 in ((2.0, 24.0), (-24.0, -2.0)):
    cuts.append(pocket_box(36.0, y0, 54.0, y1, ZB - 6.0, ZB + 1))

third = (X0 + 18.0 + 30.0 + 34.0) if FAULT == "chain_from_left" else (X1 - 34.0)
for x in (X0 + 18.0, X0 + 18.0 + 30.0, third):
    cuts.append(Part.makeCylinder(TAP["M3"] / 2, 7.0, V(x - NUDGE, YB + 1, 13.0 + NUDGE), V(0, -1, 0)))
cuts.append(Part.makeBox(8.0, 4.0, ZB + 2, V(10.0 - 4.0, -YB - 1, -1)))

nrm = V(math.sin(a), 0, math.cos(a))
down = V(math.cos(a), 0, -math.sin(a))
for y in (16.0, -16.0):
    entry = V(fold, y + NUDGE, ZB) + down * (6.0 + NUDGE)
    if FAULT == "sensor_vertical":
        cuts.append(Part.makeCylinder(TAP["M4"] / 2, 9.0, entry + V(0, 0, 1.0), V(0, 0, -1)))
    else:
        cuts.append(Part.makeCylinder(TAP["M4"] / 2, 9.0, entry + nrm * 1.0, nrm * -1))

left_hand = body.cut(cuts[0].multiFuse(cuts[1:])).removeSplitter()
shape = left_hand if FAULT == "left_hand" else left_hand.mirror(V(0, 0, 0), V(1, 0, 0))
assert shape.isValid() and len(shape.Solids) == 1, (shape.isValid(), len(shape.Solids))
doc = App.newDocument("Housing")
doc.addObject("Part::Feature", "AH30R").Shape = shape.Solids[0]
doc.recompute()
doc.saveAs("/workspace/housing_rh.FCStd")
print("saved", round(shape.Volume, 3), FAULT or "")
