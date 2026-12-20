"""Apply CN-047 to the knee joint KJ-100 from its unlabelled, unassembled Rev A parts, and save Rev B assembled.

This is also the fairness proof for the task: every graded value is derived here from the agent's inputs alone.
1. Identify the parts by their geometry: the four identical smallest parts are the screws, the two identical
   rings with chamfered edges the bearings, the largest part the housing; the others by their shape (the shaft is
   the longest part along its axis, the cover has holes off its axis, the circlip is the thinnest ring, the outer
   spacer the larger of the two remaining rings).
2. Put every part on one axis: the housing's frame (Z on the bearing seat's axis, Z = 0 on the back face, +Z
   towards the open end of the seat) and each other part's own axis turned onto it, its features the right way
   round (the shaft's flange at the back, the cover's spigot into the seat, the screw heads out).
3. Measure Rev A in that frame: the seat shoulder, the housing's front face, the cover's spigot height, the
   shaft's groove, the inner stack's play; and the Rev A sizes that the tables confirm.
4. Build Rev B from the tables (6201, its d_a and D_a, the fits at the middle of their zone for the new sizes),
   place every part by its stack, and move everything into the frame of the housing's STEP file.

The cases in cases/ run this file with FAULT set; the reference solution leaves it unset.
"""

import glob
import math
import os
import re

import FreeCAD as App
import Part

V = App.Vector
FAULT = globals().get("FAULT")
IN = "/workspace/input/"


# ------------------------------------------------------------------------------------------------ tables
def rows(path):
    out = {}
    for line in open(IN + path).read().splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 2 and cells[0] and not cells[0].startswith(("-", "Bearing", "Fit")):
            out[cells[0]] = cells[1:]
    return out


bearings = {k: [float(x) for x in v] for k, v in rows("standards/bearings.txt").items() if re.fullmatch(r"\d{4}", k)}
fit_rows = rows("standards/fits.txt")
ranges = [tuple(float(x) for x in re.findall(r"[\d.]+", r)) for r in
          next(l for l in open(IN + "standards/fits.txt").read().splitlines() if l.startswith("Fit") and "|" in l).split("|")[1:]]


def mid(size, fit):
    for (lo, hi), cell in zip(ranges, fit_rows[fit]):
        if lo < size <= hi:
            up, low = (0.0 if v == "0" else float(v) for v in cell.split("/"))
            return size + (up + low) / 2
    raise SystemExit((size, fit))


old, new = bearings["6001"], bearings["6201"]
d, D, B, r, da, Da = new

# ------------------------------------------------------------------------------------------------ identify
parts = {os.path.basename(f)[:-5]: Part.read(f) for f in sorted(glob.glob(IN + "parts/*.step"))}


def cylinders(shape):
    return [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomCylinder"]


def axis(shape):
    """(point, unit direction) of the axis of the shape's largest cylinder."""
    c = max(cylinders(shape), key=lambda f: f.Surface.Radius)
    return c.Surface.Center, c.Surface.Axis.normalize()


def to_axis(shape, point, direction):
    """Matrix moving point to the origin and direction onto +Z."""
    rot = App.Rotation(direction, V(0, 0, 1))
    return App.Placement(rot.multVec(point * -1), rot).toMatrix()


def moved(shape, matrix):
    s = shape.copy()
    s.transformShape(matrix)
    return s


vols = {n: round(s.Volume, 2) for n, s in parts.items()}
groups = {}
for n, v in vols.items():
    groups.setdefault(v, []).append(n)
screws = next(g for g in groups.values() if len(g) == 4)
brgs = next(g for g in groups.values() if len(g) == 2)
housing = max(vols, key=vols.get)
rest = [n for n in parts if n not in screws + brgs + [housing]]


def local(n):
    p, dvec = axis(parts[n])
    return moved(parts[n], to_axis(parts[n], p, dvec))


loc = {n: local(n) for n in rest}
shaft = max(rest, key=lambda n: loc[n].BoundBox.ZLength)
cover = next(n for n in rest if any(abs(f.Surface.Center.x) + abs(f.Surface.Center.y) > 5 for f in cylinders(loc[n])))
rings = sorted((n for n in rest if n not in (shaft, cover)), key=lambda n: loc[n].BoundBox.ZLength)
circlip = rings[0]
outer_sp, inner_sp = sorted(rings[1:], key=lambda n: -loc[n].BoundBox.XLength)

# ------------------------------------------------------------------------------------------------ housing frame
H = parts[housing]
seat_faces = [f for f in cylinders(H) if f.Surface.Radius > 10]
seat_face = max(seat_faces, key=lambda f: f.Surface.Radius)
p, dvec = seat_face.Surface.Center, seat_face.Surface.Axis.normalize()
M = to_axis(H, p, dvec)
Hc = moved(H, M)
seat_c = max(cylinders(Hc), key=lambda f: f.Surface.Radius)
land_c = min((f for f in cylinders(Hc) if f.Surface.Radius > 10), key=lambda f: f.Surface.Radius)
if land_c.BoundBox.ZMin > seat_c.BoundBox.ZMin:                  # +Z must run from the land (back) to the seat (front)
    flip = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 180)).toMatrix()
    M = flip.multiply(M)
    Hc = moved(H, M)
shift = App.Placement(V(0, 0, -Hc.BoundBox.ZMin), App.Rotation()).toMatrix()
M = shift.multiply(M)                                            # file frame -> joint frame
Hc = moved(H, M)
back = M.inverse()                                               # joint frame -> the housing's file frame
seat_c = max(cylinders(Hc), key=lambda f: f.Surface.Radius)
land_c = min((f for f in cylinders(Hc) if f.Surface.Radius > 10), key=lambda f: f.Surface.Radius)
seat_z, front_z = seat_c.BoundBox.ZMin, Hc.BoundBox.ZMax
taps = [f.Surface.Center for f in cylinders(Hc) if f.Surface.Radius < 2 and f.BoundBox.ZMax > front_z - 1e-6]
seat_old, land_old = 2 * seat_c.Surface.Radius, 2 * land_c.Surface.Radius
assert abs(seat_old - mid(old[1], "H7")) < 1e-4 and abs(land_old - old[5]) < 1e-4  # Rev A meets the tables


def oriented(n, big_end_down):
    """The part on its axis, flipped so that its largest-radius cylinder is at the low (True) or high end."""
    s = loc[n] if n in loc else local(n)
    c = max(cylinders(s), key=lambda f: f.Surface.Radius)
    low = c.BoundBox.ZMin - s.BoundBox.ZMin < s.BoundBox.ZMax - c.BoundBox.ZMax
    if low != big_end_down:
        s = moved(s, App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 180)).toMatrix())
    return s


def at_z(s, z_from, z_to):
    return s.translated(V(0, 0, z_to - z_from))


# cover: spigot into the seat, flange on the front face
cv = oriented(cover, False)
flange_c = max(cylinders(cv), key=lambda f: f.Surface.Radius)
cv = at_z(cv, flange_c.BoundBox.ZMin, front_z)
spigot_c = max((f for f in cylinders(cv) if f.Surface.Radius < 20 and f.BoundBox.ZMin < front_z - 1e-6), key=lambda f: f.Surface.Radius)
face_z = cv.BoundBox.ZMin                                        # bearing B's outer face
hole_c = next(f for f in cylinders(cv) if abs(f.Surface.Center.x) + abs(f.Surface.Center.y) > 5)
a_cover = math.atan2(hole_c.Surface.Center.y, hole_c.Surface.Center.x)
a_tap = math.atan2(taps[0].y, taps[0].x)
cv = cv.rotated(V(0, 0, 0), V(0, 0, 1), math.degrees(a_tap - a_cover))
cover_bore = 2 * min(f.Surface.Radius for f in cylinders(cv) if abs(f.Surface.Center.x) + abs(f.Surface.Center.y) < 1e-6)
assert abs(2 * spigot_c.Surface.Radius - mid(old[1], "g6")) < 1e-4

# shaft: flange at the back, journal starting at the seat shoulder
sh = oriented(shaft, True)
journal_c = min((f for f in cylinders(sh) if f.Surface.Radius > 5.9), key=lambda f: f.Surface.Radius)
sh = at_z(sh, journal_c.BoundBox.ZMin, seat_z)
groove = min(cylinders(sh), key=lambda f: f.Surface.Radius)
groove_z = groove.BoundBox.ZMin                                  # circlip face: end of the inner stack
flange_face = max(cylinders(sh), key=lambda f: f.Surface.Radius).BoundBox.ZMax
inner_old = loc[inner_sp]
play = 0.0 if FAULT == "no_play" else round(groove_z - seat_z - 2 * old[2] - inner_old.BoundBox.ZLength, 6)
inner_bore = 2 * min(f.Surface.Radius for f in cylinders(inner_old))

cl = loc[circlip]
cl = at_z(cl, cl.BoundBox.ZMin, groove_z)

scr = []
for k, t in enumerate(taps):
    s = oriented(screws[k], False)                               # head (largest cylinder) at the top
    head = max(cylinders(s), key=lambda f: f.Surface.Radius)
    s = at_z(s, head.BoundBox.ZMin, cv.BoundBox.ZMax).translated(V(t.x, t.y, 0))
    scr.append(s)

# ------------------------------------------------------------------------------------------------ Rev B
keep = FAULT == "abutments_unchanged"
H7, g6 = mid(D, "H7"), mid(D, "g6")
if FAULT == "same_offsets":
    H7, g6 = D + (mid(old[1], "H7") - old[1]), D + (mid(old[1], "g6") - old[1])


def cyl(dd, z0, z1):
    return Part.makeCylinder(dd / 2, z1 - z0, V(0, 0, z0))


def tube(od, idd, z0, z1):
    return cyl(od, z0, z1).cut(cyl(idd, z0 - 1, z1 + 1))


out = {}
out[housing] = Hc.cut(cyl(H7, seat_z, front_z + 1).fuse(cyl(old[5] if keep else Da, -1, seat_z + 0.5))).removeSplitter()
out[shaft] = sh if keep else sh.fuse(cyl(da, flange_face, seat_z)).removeSplitter()
if FAULT == "journal_refit":
    out[shaft] = out[shaft].cut(tube(20, d, seat_z + 0.5, face_z)).fuse(cyl(d, seat_z, face_z - 1)).removeSplitter()
lib = Part.read(IN + "library/bearing_6201.step")
lb = lib.BoundBox.ZMin
bear = [lib.translated(V(0, 0, seat_z - lb)), lib.translated(V(0, 0, face_z - B - lb))]
if FAULT == "old_bearings":
    bear = [at_z(loc[b_] if b_ in loc else local(b_), local(b_).BoundBox.ZMin, z) for b_, z in zip(brgs, (seat_z, face_z - old[2]))]
if FAULT == "swap_instances":                                 # the identical instances in the other order
    brgs, screws = brgs[::-1], screws[::-1]
out[brgs[0]], out[brgs[1]] = bear
out_len = (loc[outer_sp].BoundBox.ZLength if FAULT == "outer_spacer_rev_a_length" else face_z - seat_z - 2 * B)
out[outer_sp] = tube(g6, old[5] if keep else Da, seat_z + B, seat_z + B + out_len)
out[inner_sp] = tube(old[4] if keep else da, inner_bore, seat_z + B, groove_z - B - play)
if FAULT == "cover_unchanged":
    out[cover] = cv
else:
    newc = cv.cut(cyl(2 * 20, face_z - 1, front_z)).fuse(tube(g6, cover_bore, face_z, front_z))
    if FAULT == "cover_bore_to_da":
        newc = newc.cut(cyl(Da, face_z - 1, front_z + 20))
    out[cover] = newc.removeSplitter()
out[circlip] = cl
for n, s in zip(screws, scr):
    out[n] = s

doc = App.newDocument("KneeJointRevB")
for name, shape in out.items():
    s = shape.Solids[0] if len(shape.Solids) == 1 else shape
    if FAULT != "joint_frame":
        s = moved(s, back)                                       # into the frame of the housing's file
    assert s.isValid(), name
    obj = doc.addObject("Part::Feature", name)
    obj.Label = name
    obj.Shape = s
doc.recompute()
doc.saveAs("/workspace/knee_joint_rev_b.FCStd")
print("saved; roles:", {"housing": housing, "shaft": shaft, "cover": cover, "circlip": circlip, "outer": outer_sp,
                        "inner": inner_sp, "bearings": brgs, "screws": screws}, "play", play, FAULT or "")
