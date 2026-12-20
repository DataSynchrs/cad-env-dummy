"""Make this task's inputs and answer key (run once by the task author, not by the agent or the verifier).

Run inside the task's agent image from the task folder:
    docker run --rm -v "$PWD":/t -w /t --user root <agent image> cad-run source/make_inputs.py

Two lower legs from the Open Dynamic Robot Initiative, each with its foot mechanism, side by side in one frame
(millimetres, Z up, both knee axes along X):

  leg A  the lower leg with the optical foot contact switch (source/odri/, the publisher's STEP files): the
         structure base (fixed), the fork bolted to it, the foot ring that floats between the two bosses (unloaded:
         centred, so it touches neither), the steel pin that rides in the base's guide, the two joint screws and the
         two knee screws;
  leg B  the 200 mm lower leg with the passive ankle (source/odri/biped/, cut from the biped's published assembly
         by extract_biped.py): the leg structure (fixed), the ankle pin pressed through leg and foot, the line
         foot, four silicone tube pieces on the foot's two arms, the M2.5 x 20 post with a washer under its head
         and under its locknut, and the two knee screws.

The joint screws of leg A are the publisher's M2.5 x 6 model (from the biped); its knee screws are the same M3 x 12
model as leg B's, so the four knee screws are one kind. The leg A dowel pin is ours (1.5 x 12, the published
length; the source gives no model of it).

Where each part goes, from the geometry:
  leg A  fork on the base's joint face with its two screw holes on the base's (as the publisher's files place it);
         foot ring coaxial with the Ø15 bosses (axis X, Y = 0, Z = -160) and centred between them, pin hole on the
         vertical axis facing up the leg; joint screws coaxial with the Ø2.65 holes, under-head face on the fork's
         counterbore floor (X = -2); knee screws coaxial with the Ø3.1 knee holes (Y = +-8, Z = 0), under-head face
         on the counterbore floor (X = 3); pin in the foot's Ø1.55 hole, its end on the hole's bottom.
  leg B  as the biped's assembly places it, moved rigidly into this frame (knee axis on the X axis line through
         (60, 0, 0), the leg's ground direction along -Z); the foot is the passive joint and is set flat (its long
         axis parallel to the ground plane, i.e. along Y), as in the source; the ankle pin is centred in the leg
         (as in the source: 0.5 mm out on each side); the tube pieces may sit anywhere on the foot's plain arms.

Left out: the contact switch's twelve silicone centring elements, its rubber sole and sensor board, and leg B's
rubber band, because nothing in the supplied geometry fixes their shape or seat (the elements are compressed in
the pockets, the sole is bonded and cut to length, the band is stretched).

Writes environment/input/parts/*.step (the two fixed parts under descriptive names, every other kind once under a
neutral name, turned about an oblique axis and moved away; three stock parts that belong to neither leg are among
them), environment/input/parts-list.md, the same STEP files for the verifier, tests/verifier/assembly.json (the
answer key), solution/motions.json (the reference motions, and where each stock part would sit if used by
mistake) and source/report.json (what was measured).

Freedoms (every other right answer) are found here by measuring, in the assembled reference:
  spin    fasteners, pins, washers, nut and tubes turn freely about their own axis;
  swap    identical parts may take each other's places;
  turns   each part other than the screws and the nut (which go in one way only) is turned a half turn about each of its principal axes and a quarter
          turn about each frame axis, through its centre; a turned part that still touches everything it touched
          and reaches into no part deeper than the design does is also right;
  post    the post screw put in from the other side, with its locknut turned to match, when that fits the same way;
  play    each tube piece may slide along the foot's arm until it reaches the hub or the leg (deeper than the design)
          or its end leaves the plain Ø11 arm.
"""

import json
import math
from pathlib import Path
import shutil

import sys

import FreeCAD as App
import Part

V = App.Vector
HERE = Path(__file__).resolve().parent
TASK = HERE.parent
ODRI = HERE / "odri"
OUT = TASK / "environment" / "input" / "parts"
COPY = TASK / "tests" / "inputs" / "input" / "parts"
sys.path.insert(0, str(TASK / "tests" / "lib"))
import cadassembly as ca  # noqa: E402  (the grader's own turn-free comparison)

LIMIT = 0.05            # mm: placement limit
TOUCH = 0.02            # mm: two parts touch when this close
SLACK = 0.01            # mm: a turned or slid part may reach this much deeper than the design does
PIN_HOLE_BOTTOM = -150.1
JOINT_Z = (-114.0, -132.0)
JOINT_SEAT_X = -2.0
KNEE_Y = (8.0, -8.0)
KNEE_SEAT_X = 3.0
# Leg B: the biped's frame (Y up) turned a quarter turn about X (Y -> Z), its knee axis centre moved to (60, 0, 0).
B_KNEE = V(-125.4, -195.75, 209.32)
B_ROT = App.Rotation(V(1, 0, 0), 90)
B_MOVE = App.Placement(V(60, 0, 0) - B_ROT.multVec(B_KNEE), B_ROT)


def solid(path):
    shape = Part.read(str(path))
    assert len(shape.Solids) == 1, path
    return shape.Solids[0]


def rows(placement):
    m = placement.toMatrix()
    return [[round(v, 12) for v in (m.A11, m.A12, m.A13, m.A14)], [round(v, 12) for v in (m.A21, m.A22, m.A23, m.A24)],
            [round(v, 12) for v in (m.A31, m.A32, m.A33, m.A34)]]


def moved(shape, placement):
    out = shape.copy()
    out.transformShape(placement.toMatrix(), True)
    return out


def near(a, b, gap=TOUCH):
    """Distance between two solids is at most ``gap`` (bounding boxes checked first: distToShape is slow)."""
    box = App.BoundBox(a.BoundBox)
    box.enlarge(gap)
    return box.intersect(b.BoundBox) and a.distToShape(b)[0] <= gap


def depth(a, b):
    """Mean thickness of the overlap of two solids (twice its volume over its area), as the grader measures it."""
    if not a.BoundBox.intersect(b.BoundBox):
        return 0.0
    try:
        c = a.common(b)
    except (ValueError, Part.OCCError):
        return math.inf      # the kernel cannot intersect them: counted as a clash (the grader does the same)
    return 2.0 * c.Volume / c.Area if c.Volume > 1e-6 and c.Area > 0 else 0.0


def hausdorff(a, b):
    import numpy
    p = numpy.array([[v.X, v.Y, v.Z] for v in a.Vertexes])
    q = numpy.array([[v.X, v.Y, v.Z] for v in b.Vertexes])
    d = numpy.sqrt(((p[:, None, :] - q[None, :, :]) ** 2).sum(axis=2))
    return float(max(d.min(axis=0).max(), d.min(axis=1).max()))


def axis_of(shape):
    """Axis (point, unit direction) of the largest cylindrical face."""
    face = max((f for f in shape.Faces if type(f.Surface).__name__ == "Cylinder"), key=lambda f: f.Area)
    d = V(face.Surface.Axis)
    d.normalize()
    return V(face.Surface.Center), d


def screw_seat(shape):
    """(point on the axis in the under-head plane, unit direction from head to tip) of a socket head screw."""
    c, d = axis_of(shape)
    cyl = [f for f in shape.Faces if type(f.Surface).__name__ == "Cylinder" and abs(abs(V(f.Surface.Axis).dot(d)) - 1) < 1e-6]
    head = max(cyl, key=lambda f: f.Surface.Radius)
    hh = [(v.Point - c).dot(d) for v in head.Vertexes]
    shank = [(v.Point - c).dot(d) for f in cyl if abs(f.Surface.Radius - min(g.Surface.Radius for g in cyl if g.Area > 1)) < 1e-6
             for v in f.Vertexes]
    if sum(shank) / len(shank) < sum(hh) / len(hh):
        d = -d
        hh = [-h for h in hh]
    end = max(hh)                                    # head's end on the shank side
    planes = [(f.CenterOfMass - c).dot(d) for f in shape.Faces if type(f.Surface).__name__ == "Plane"
              and abs(abs(f.normalAt(0, 0).dot(d)) - 1) < 1e-6]
    under = min((h for h in planes if end - 1e-6 <= h <= end + 0.5), key=lambda h: h - end)
    return c + d * under, d


def align(src_point, src_dir, dst_point, dst_dir):
    """Placement taking a point and direction onto another (the turn about the direction is the smallest)."""
    a, b = V(src_dir).normalize(), V(dst_dir).normalize()
    if a.dot(b) > 1 - 1e-12:
        rot = App.Rotation()
    elif a.dot(b) < -1 + 1e-12:
        perp = a.cross(V(1, 0, 0) if abs(a.x) < 0.9 else V(0, 1, 0)).normalize()
        rot = App.Rotation(perp, 180)
    else:
        rot = App.Rotation(a, b)
    return App.Placement(dst_point - rot.multVec(src_point), rot)


def pin_model(d, length, chamfer):
    body = Part.makeCylinder(d / 2, length)
    edges = [e for e in body.Edges if e.Curve.TypeId == "Part::GeomCircle"]
    return body.makeChamfer(chamfer, edges).Solids[0]


def principal_axes(shape):
    m = shape.MatrixOfInertia
    import numpy
    a = numpy.array([[m.A11, m.A12, m.A13], [m.A21, m.A22, m.A23], [m.A31, m.A32, m.A33]])
    _, vecs = numpy.linalg.eigh(a)
    return [V(*vecs[:, k]) for k in range(3)]


def main():
    biped = ODRI / "biped"
    base = solid(ODRI / "lower_leg_structure_base.step")
    leg_b_src = solid(biped / "lower_leg_structure_200mm.step")
    m25x6 = solid(biped / "shcs_m2.5x6.step")
    m3x12 = solid(biped / "shcs_m3x12_a.step")
    pin15 = pin_model(1.5, 12.0, 0.2)

    # Assembled placement of each model (model frame -> assembly frame), by kind.
    seat_m25, dir_m25 = screw_seat(m25x6)
    seat_m3, dir_m3 = screw_seat(m3x12)
    kinds = {   # kind: (model, description, quantity)
        "fork": (solid(ODRI / "lower_leg_structure_fork.step"), "Contact-switch leg: structure fork (printed)"),
        "switch_foot": (solid(ODRI / "foot_structure.step"), "Contact-switch leg: foot ring (printed)"),
        "joint_screw": (m25x6, "Socket head cap screw ISO 4762 M2.5 x 6"),
        "switch_pin": (pin15, "Steel dowel pin 1.5 mm x 12 mm"),
        "knee_screw": (m3x12, "Socket head cap screw ISO 4762 M3 x 12"),
        "ankle_foot": (solid(biped / "foot_structure.step"), "Ankle leg: line foot (printed)"),
        "ankle_pin": (solid(biped / "pin_5_28.step"), "Steel pin 5 mm x 28 mm"),
        "post_screw": (solid(biped / "shcs_m2.5x20.step"), "Socket head cap screw ISO 4762 M2.5 x 20"),
        "washer": (solid(biped / "washer_a.step"), "Washer 3 x 5.8 x 0.5 (M2.5)"),
        "locknut": (solid(biped / "locknut.step"), "Locknut M2.5, nylon insert"),
        "tube_long": (solid(biped / "tube_25_a.step"), "Silicone tube 11 x 15 mm, 25 mm long"),
        "tube_short": (solid(biped / "tube_8_a.step"), "Silicone tube 11 x 15 mm, 8 mm long"),
    }
    b_copy = {   # leg B parts: kind and the source solid it is placed from (source position -> B_MOVE)
        "ankle_foot": ("ankle_foot", "foot_structure"), "ankle_pin": ("ankle_pin", "pin_5_28"),
        "post_screw": ("post_screw", "shcs_m2.5x20"), "washer_1": ("washer", "washer_a"),
        "washer_2": ("washer", "washer_b"), "locknut": ("locknut", "locknut"),
        "tube_long_1": ("tube_long", "tube_25_a"), "tube_long_2": ("tube_long", "tube_25_b"),
        "tube_short_1": ("tube_short", "tube_8_a"), "tube_short_2": ("tube_short", "tube_8_b"),
        "knee_screw_b1": ("knee_screw", "shcs_m3x12_a"), "knee_screw_b2": ("knee_screw", "shcs_m3x12_b"),
    }

    # assembled[name] = (kind, placement taking the kind's model to its assembled place)
    assembled = {
        "fork": ("fork", App.Placement()),
        "switch_foot": ("switch_foot", App.Placement(V(0, 0, -160), App.Rotation(V(1, 0, 0), 90))),
        "switch_pin": ("switch_pin", App.Placement(V(0, 0, PIN_HOLE_BOTTOM), App.Rotation())),
    }
    for i, z in enumerate(JOINT_Z):
        assembled[f"joint_screw_{i + 1}"] = ("joint_screw", align(seat_m25, dir_m25, V(JOINT_SEAT_X, 0, z), V(1, 0, 0)))
    for i, y in enumerate(KNEE_Y):
        assembled[f"knee_screw_a{i + 1}"] = ("knee_screw", align(seat_m3, dir_m3, V(KNEE_SEAT_X, y, 0), V(1, 0, 0)))
    for name, (kind, src) in b_copy.items():
        model = kinds[kind][0]
        source = solid(biped / f"{src}.step")
        # The model of this kind is one of the source solids; find the motion model -> this source copy.
        if hausdorff(model, source) <= 1e-6:
            to_source = App.Placement()
        else:   # another copy of the same kind: match axis and seat (fasteners, tubes, washers)
            pm, dm = (screw_seat(model) if kind == "knee_screw" else axis_of(model))
            ps, ds = (screw_seat(source) if kind == "knee_screw" else axis_of(source))
            if kind != "knee_screw":   # tubes and washers: put the two centres of mass together
                pm, ps = model.CenterOfMass, source.CenterOfMass
                if dm.dot(ds) < 0:
                    dm = -dm
            to_source = align(pm, dm, ps, ds)
            # the same solid up to a turn about its own axis (these parts all turn freely about it)
            got = moved(model, to_source)
            err, _ = ca.vertex_error(ca._signature(ca.points(got), list(ps), list(ds)),
                                     ca._signature(ca.points(source), list(ps), list(ds)))
            assert err <= 1e-4 and (got.CenterOfMass - source.CenterOfMass).Length <= 1e-4, name
        assembled[name] = (kind, B_MOVE.multiply(to_source))

    placed = {n: moved(kinds[k][0], p) for n, (k, p) in assembled.items()}
    fixed = {"base_a": base, "leg_b": moved(leg_b_src, B_MOVE)}
    every = {**fixed, **placed}

    # Overlaps the reference itself has (press-fit pin, screw heads on counterbore floors), by pair of parts.
    names = list(every)
    design, touching = {}, {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            # contacts with a small part (a fastener, pin, washer, tube) only: distToShape between two large
            # printed parts takes too long, and those contacts are kept by the fasteners and the overlap test
            if min(every[a].Volume, every[b].Volume) < 1000 and near(every[a], every[b]):
                touching.setdefault(a, set()).add(b)
                touching.setdefault(b, set()).add(a)
            d = depth(every[a], every[b])
            if d > 0:
                design[f"{a}+{b}"] = d

    def design_of(a, b):
        return design.get(f"{a}+{b}", design.get(f"{b}+{a}", 0.0))

    def fits(name, shape, ignore=()):
        """True when ``shape`` (part ``name`` moved) reaches into no other part deeper than the design does."""
        for o, other in every.items():
            if o == name or o in ignore:
                continue
            if depth(shape, other) > design_of(name, o) + SLACK:
                return False
        return True

    spin_kinds = {"joint_screw", "knee_screw", "switch_pin", "ankle_pin", "post_screw", "washer", "locknut",
                  "tube_long", "tube_short"}
    report = {"design_overlap_depth_mm": {k: round(v, 4) for k, v in design.items()}, "turns": {}, "play": {}}
    spec_parts = [{"name": "base_a", "file": "contact_switch_leg_base.step", "fixed": True},
                  {"name": "leg_b", "file": "ankle_leg_structure.step", "fixed": True}]
    freedoms = {}
    turn_kinds = {"fork", "switch_foot", "ankle_foot", "switch_pin", "ankle_pin", "washer", "tube_long", "tube_short"}
    for name, (kind, _) in assembled.items():
        shape = placed[name]
        entry = {}
        if kind in spin_kinds:
            point, direction = axis_of(shape)
            entry["spin"] = {"axis": [direction.x, direction.y, direction.z], "point": [point.x, point.y, point.z]}
        # Turns about the part's centre: half turns about its principal axes, quarter turns about the frame axes.
        centre = shape.CenterOfMass
        tries = [(a, 180) for a in principal_axes(shape)] + [(V(*e), ang) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))
                                                                 for ang in (90, 270)]
        found = []
        if kind not in turn_kinds:      # screws and the nut go in one way only (head on its seat, nut face down)
            tries = []
        for axis, angle in tries:
            if "spin" in entry and abs(abs(axis.dot(V(*entry["spin"]["axis"]))) - 1) < 1e-6:
                continue                                   # a turn about the spin axis is the spin itself
            alt = shape.copy()
            alt.rotate(centre, axis, angle)
            if hausdorff(alt, shape) <= LIMIT:
                continue                                   # the same shape in the same place
            if "spin" in entry:   # the turned shape may coincide with the reference up to a spin
                pt, ax = entry["spin"]["point"], entry["spin"]["axis"]
                err, _ = ca.vertex_error(ca._signature(ca.points(alt), pt, ax), ca._signature(ca.points(shape), pt, ax))
                c1, c2 = alt.CenterOfMass, shape.CenterOfMass
                if err <= LIMIT and (c1 - c2).Length <= LIMIT:
                    continue
            if any(not near(alt, every[o]) for o in touching.get(name, ())):
                continue                                   # no longer on everything it sat on
            if not fits(name, alt):
                continue
            if any(abs(abs(axis.dot(V(*t["axis"]))) - 1) < 1e-6 and t["angle"] == angle for t in found):
                continue
            found.append({"axis": [round(axis.x, 12), round(axis.y, 12), round(axis.z, 12)],
                          "point": [centre.x, centre.y, centre.z], "angle": angle})
        if found:
            entry["turns"] = found
            report["turns"][name] = found
        freedoms[name] = entry

    # The ankle foot end for end on its pin (a half turn about the line through the pin's centre at right angles to
    # both the pin and the foot): the pin, the leg and the tubes do not tell its two ends apart.
    pin_c, pin_d = placed["ankle_pin"].CenterOfMass, axis_of(placed["ankle_pin"])[1]
    foot_d = axis_of(placed["tube_long_1"])[1]
    across = foot_d.cross(pin_d).normalize()
    alt = placed["ankle_foot"].copy()
    alt.rotate(pin_c, across, 180)
    report["ankle_foot_end_for_end"] = {"distance_mm": round(hausdorff(alt, placed["ankle_foot"]), 4),
                                        "fits": fits("ankle_foot", alt)}
    if hausdorff(alt, placed["ankle_foot"]) > LIMIT and fits("ankle_foot", alt):
        freedoms["ankle_foot"].setdefault("turns", []).append(
            {"axis": [across.x, across.y, across.z], "point": [pin_c.x, pin_c.y, pin_c.z], "angle": 180})

    # The post: screw from the other side, locknut turned to match (a half turn about X through the middle of the
    # two washers' outer faces, which maps each washer's seat onto the other's).
    w1, w2 = placed["washer_1"].CenterOfMass, placed["washer_2"].CenterOfMass
    mid = (w1 + w2) * 0.5
    flip = {n: placed[n].copy() for n in ("post_screw", "locknut", "washer_1", "washer_2")}
    for s in flip.values():
        s.rotate(mid, V(1, 0, 0), 180)
    post_ok = all(fits(n, s, ignore=("post_screw", "locknut", "washer_1", "washer_2")) for n, s in flip.items()) and \
        all(depth(flip[a], flip[b]) <= max(design_of(a, b), design_of(b, a)) + SLACK
            for a in flip for b in flip if a < b) and \
        (flip["washer_1"].CenterOfMass - placed["washer_2"].CenterOfMass).Length <= LIMIT
    report["post_reversed"] = {n: fits(n, s, ignore=("post_screw", "locknut", "washer_1", "washer_2"))
                               for n, s in flip.items()}
    report["post_reversed_fits"] = post_ok
    if post_ok:
        for n in ("post_screw", "locknut"):
            freedoms[n].setdefault("turns", []).append(
                {"axis": [1.0, 0.0, 0.0], "point": [mid.x, mid.y, mid.z], "angle": 180})

    # Tube play along the foot's arm: slide until it reaches into a part deeper than the design (hub, leg) or its
    # end leaves the plain Ø11 arm.
    foot = placed["ankle_foot"]
    arms = [f for f in foot.Faces if type(f.Surface).__name__ == "Cylinder" and abs(f.Surface.Radius - 5.5) < 1e-6]
    _, fdir = axis_of(placed["tube_long_1"])
    fpoint = V(arms[0].Surface.Center)
    span = [(v.Point - fpoint).dot(fdir) for f in arms for v in f.Vertexes]
    arm_lo, arm_hi = min(span), max(span)
    tubes = [n for n in assembled if n.startswith("tube_")]

    def tube_ok(name, shift):
        s = placed[name].copy()
        s.translate(fdir * shift)
        h = [(v.Point - fpoint).dot(fdir) for v in s.Vertexes]
        if min(h) < arm_lo - 1e-6 or max(h) > arm_hi + 1e-6:
            return False
        return fits(name, s, ignore=tubes)

    def reach(name, sign):
        lo, hi = 0.0, 0.05
        while tube_ok(name, sign * hi) and hi < 80:
            lo, hi = hi, hi * 2
        for _ in range(30):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if tube_ok(name, sign * m) else (lo, m)
        return lo

    for name in tubes:
        low, high = -reach(name, -1), reach(name, +1)
        freedoms[name]["play"] = {"axis": [fdir.x, fdir.y, fdir.z], "min": round(low, 3), "max": round(high, 3)}
        report["play"][name] = [round(low, 3), round(high, 3)]

    # Supplied files: the fixed parts as they are, every kind once under a neutral name, turned and moved away.
    decoys = {   # stock parts that belong to neither leg
        "m2.5x10": (solid(biped / "shcs_m2.5x10.step"), "joint_screw"),
        "m3x16": (solid(biped / "shcs_m3x16.step"), "knee_screw"),
        "pin_1.5x8": (pin_model(1.5, 8.0, 0.2), "switch_pin"),
    }
    order = ["post_screw", "switch_foot", "m3x16", "tube_short", "knee_screw", "fork", "washer", "pin_1.5x8",
             "ankle_pin", "joint_screw", "locknut", "ankle_foot", "m2.5x10", "tube_long", "switch_pin"]
    turns_ = [((2, -1, 3), 233.0), ((1, 2, 2), 117.0), ((-3, 1, 2), 71.0), ((1, 1, 0), 40.0), ((1, -2, 1), 52.0),
              ((2, 3, -1), 157.0), ((-1, 2, 1), 301.0), ((3, -1, -2), 199.0), ((1, 3, 2), 83.0), ((-2, -1, 1), 266.0),
              ((2, 2, -3), 141.0), ((1, -1, -1), 318.0), ((3, 2, 1), 27.0), ((-1, -3, 2), 174.0), ((2, -3, -1), 249.0)]
    file_of, supplied_of = {}, {}
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.rmtree(COPY, ignore_errors=True)
    OUT.mkdir(parents=True)
    COPY.mkdir(parents=True)
    base.exportStep(str(OUT / "contact_switch_leg_base.step"))
    fixed["leg_b"].exportStep(str(OUT / "ankle_leg_structure.step"))
    for k, key in enumerate(order):
        model = decoys[key][0] if key in decoys else kinds[key][0]
        angle_k = 2 * math.pi * k / len(order)
        offset = V(160 * math.cos(angle_k) + 30, 160 * math.sin(angle_k) + 60, -90 + 25 * math.sin(3 * angle_k))
        axis, angle = turns_[k]
        placement = App.Placement(offset, App.Rotation(V(*axis), angle)).multiply(App.Placement(-model.CenterOfMass, App.Rotation()))
        file = f"part_{k + 1:02d}.step"
        moved(model, placement).exportStep(str(OUT / file))
        file_of[key], supplied_of[key] = file, placement
    supplied = {key: solid(OUT / file_of[key]) for key in order}

    def motion(key, model_to_assembled):          # supplied file -> assembled
        return model_to_assembled.multiply(supplied_of[key].inverse())

    weights = {"fork": 1.0, "switch_foot": 1.0, "switch_pin": 1.0, "joint_screw": 0.5, "knee_screw": 0.5,
               "ankle_foot": 1.0, "ankle_pin": 1.0, "post_screw": 1.0, "washer": 0.5, "locknut": 1.0,
               "tube_long": 0.5, "tube_short": 0.5}
    for name, (kind, place) in assembled.items():
        part = {"name": name, "file": file_of[kind], "placement": rows(motion(kind, place)), "weight": weights[kind]}
        part.update(freedoms[name])
        spec_parts.append(part)
    # check the motions rebuild the reference from the written files
    for p in spec_parts[2:]:
        m = App.Matrix(*p["placement"][0], *p["placement"][1], *p["placement"][2], 0, 0, 0, 1)
        assert hausdorff(supplied[assembled[p["name"]][0]].transformed(m), placed[p["name"]]) <= 1e-3, p["name"]

    swap = [["joint_screw_1", "joint_screw_2"], ["knee_screw_a1", "knee_screw_a2", "knee_screw_b1", "knee_screw_b2"],
            ["washer_1", "washer_2"], ["tube_long_1", "tube_long_2"], ["tube_short_1", "tube_short_2"]]
    groups = {   # sub-systems, even weights
        "switch_joint": {"parts": ["fork", "joint_screw_1", "joint_screw_2"], "weight": 1.5},
        "switch_foot_unloaded": {"parts": ["switch_foot", "switch_pin"], "weight": 1.5},
        "knee_screws": {"parts": ["knee_screw_a1", "knee_screw_a2", "knee_screw_b1", "knee_screw_b2"], "weight": 1.5},
        "ankle_joint": {"parts": ["ankle_foot", "ankle_pin"], "weight": 1.5},
        "ankle_post": {"parts": ["post_screw", "washer_1", "washer_2", "locknut"], "weight": 1.5},
        "ankle_tubes": {"parts": ["tube_long_1", "tube_long_2", "tube_short_1", "tube_short_2"], "weight": 1.5},
    }
    spec = {"version": 1, "output": "lower_legs.FCStd", "parts_dir": "input/parts", "precision_mm": LIMIT,
            "limit_mm": LIMIT, "volume_rel": 0.002, "parts": spec_parts, "swap": swap, "groups": groups,
            "identified_weight": 1.0, "interference_weight": 1.5, "interference_depth_mm": 2 * LIMIT,
            "interference_depth_allow": {k: round(v + 0.005, 4) for k, v in sorted(design.items())}}
    for f in OUT.iterdir():
        shutil.copy(f, COPY / f.name)
    (TASK / "tests" / "verifier" / "assembly.json").write_text(json.dumps(spec, indent=1) + "\n")

    motions = {"base_a": "contact_switch_leg_base.step", "leg_b": "ankle_leg_structure.step", "parts": {}, "wrong": {}}
    for name, (kind, place) in assembled.items():
        motions["parts"][name] = [file_of[kind], rows(motion(kind, place))]
    # Where a stock part would sit if used by mistake in place of the part it imitates.
    sm, sd = screw_seat(decoys["m3x16"][0])
    for name, (kind, place) in assembled.items():
        if kind == "knee_screw":
            p, d = screw_seat(placed[name])
            motions["wrong"][f"m3x16_{name}"] = [file_of["m3x16"], rows(motion("m3x16", align(sm, sd, p, d)))]
    sm, sd = screw_seat(decoys["m2.5x10"][0])
    for name in ("joint_screw_1", "joint_screw_2"):
        p, d = screw_seat(placed[name])
        motions["wrong"][f"m25x10_{name}"] = [file_of["m2.5x10"], rows(motion("m2.5x10", align(sm, sd, p, d)))]
    motions["wrong"]["pin8"] = [file_of["pin_1.5x8"], rows(motion("pin_1.5x8", App.Placement(V(0, 0, PIN_HOLE_BOTTOM), App.Rotation())))]
    motions["post_mid"] = [mid.x, mid.y, mid.z]
    motions["foot_axis"] = [fdir.x, fdir.y, fdir.z]
    motions["pin_b_axis"] = list(axis_of(placed["ankle_pin"])[1])
    motions["pin_b_point"] = list(axis_of(placed["ankle_pin"])[0])
    motions["play"] = report["play"]
    (TASK / "solution" / "motions.json").write_text(json.dumps(motions, indent=1) + "\n")

    counts = {}
    for name, (kind, _) in assembled.items():
        counts[kind] = counts.get(kind, 0) + 1
    lines = ["# Parts list", "",
             "Two lower legs, each with its foot mechanism. The two structure parts are already in place:",
             "`contact_switch_leg_base.step` (the contact-switch leg) and `ankle_leg_structure.step` (the 200 mm leg",
             "with the passive ankle). Every other part is one of the `part_NN.step` files, each used as many times as",
             "the quantity says. The list is authoritative: the folder also holds parts that are not on it.", "",
             "| Part | Quantity |", "|---|---|"]
    for kind in ["fork", "switch_foot", "switch_pin", "joint_screw", "ankle_foot", "ankle_pin", "tube_long",
                 "tube_short", "post_screw", "washer", "locknut", "knee_screw"]:
        lines.append(f"| {kinds[kind][1]} | {counts[kind]} |")
    (TASK / "environment" / "input" / "parts-list.md").write_text("\n".join(lines) + "\n")
    report["files"] = file_of
    report["arm_span"] = [round(arm_lo, 3), round(arm_hi, 3)]
    (HERE / "report.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(json.dumps(report, indent=1, default=str))


main()
