"""The actuator housing AH-30 as scanned: the one place its sizes live (task author's tool, never given to the agent).

The same part as tasks/actuator-housing, with one change so that every value is recoverable from a scan under the
design rules in input/spec.txt: the bore's entry chamfer is 1.0 (a multiple of 0.5) instead of 0.8. SPEC is the
left-hand housing AH-30-L in its datum frame: origin on datum B (the bearing bore axis) in the plane of datum A
(the mounting face), Z from A into the part, X along the block's length towards the inclined face, Y = Z x X.
``build(SPEC)`` makes that solid with FreeCAD; make_scan.py meshes it; make_task.py writes the grader's expected
values from SPEC.
"""

import math

SPEC = {
    "block": {"x0": -40.0, "x1": 70.0, "y": 36.0, "z": 26.0, "corner_r": 6.0},
    "boss": {"d": 64.0, "z1": 38.0},
    "bore": {"d": 47.0, "dev": (0.0, 0.025), "fit": "H7", "floor_z": 24.0, "chamfer": 1.0},
    "groove": {"d": 49.5, "w": 1.85, "from_front": 2.0},
    "thru": {"d": 30.0},
    "pilot": {"d": 42.0, "dev": (0.0, 0.039), "fit": "H8", "depth": 4.0},
    "boss_holes": {"thread": "M3", "depth": 6.0, "pcd": 56.0, "n": 8, "start": 22.5},
    "boss_holes_rev_b": {"n": 6, "start": 0.0},
    "back_holes": {"thread": "M3", "depth": 8.0, "pcd": 52.0, "n": 4, "start": 45.0},
    "mount": {"d": 5.5, "cb_d": 10.0, "cb_depth": 5.5,
              "at": {"M1": (-30.0, 26.0), "M2": (-30.0, -26.0), "M3": (60.0, 26.0), "M4": (60.0, -26.0)}},
    "dowel": {"d": 4.0, "dev": (0.0, 0.012), "fit": "H7", "depth": 8.0, "at": {"D1": (-30.0, 0.0), "D2": (64.0, -12.0)}},
    "back_pocket": {"cx": 46.0, "cy": 0.0, "lx": 20.0, "ly": 30.0, "depth": 7.0},
    "island": {"d": 10.0, "below_a": 1.5, "thread": "M3", "depth": 5.0},
    "side_port": {"d": 6.0, "z": 3.5},
    "incline": {"x_fold": 58.0, "angle": 30.0},
    "sensor_holes": {"thread": "M4", "depth": 8.0, "y": 16.0, "from_fold": 6.0},
    "front_pockets": {"x0": 36.0, "lx": 18.0, "ly": 22.0, "rib": 4.0, "depth": 6.0},
    "top_holes": {"thread": "M3", "depth": 6.0, "z": 13.0, "first_from_left": 18.0, "chain": 30.0,
                  "third_from_right": 34.0},
    "keyway": {"x": 10.0, "w": 8.0, "depth": 3.0},
    "pocket_r": 3.0,
    "tap_drill": {"M3": 2.5, "M4": 3.3, "M5": 4.2},
}


def mid(size):
    """A toleranced size at the middle of its tolerance zone (drawing note 4)."""
    return size["d"] + (size["dev"][0] + size["dev"][1]) / 2


def incline_frame(s=SPEC):
    """Fold point (x, z), outward unit normal (nx, nz) and down-slope unit vector (dx, dz) of the inclined face."""
    a = math.radians(s["incline"]["angle"])
    return (s["incline"]["x_fold"], s["block"]["z"]), (math.sin(a), math.cos(a)), (math.cos(a), -math.sin(a))


def hole_angles(h):
    return [h["start"] + k * 360.0 / h["n"] for k in range(h["n"])]


def top_hole_xs(s=SPEC):
    t, b = s["top_holes"], s["block"]
    first = b["x0"] + t["first_from_left"]
    return [first, first + t["chain"], b["x1"] - t["third_from_right"]]


def sensor_points(s=SPEC):
    """Centres of the two sensor holes on the inclined face, (x, y, z)."""
    (fx, fz), _, (dx, dz) = incline_frame(s)
    f = s["sensor_holes"]["from_fold"]
    return [(fx + f * dx, sy * s["sensor_holes"]["y"], fz + f * dz) for sy in (1, -1)]


def build(s=SPEC, rev="C"):
    """The left-hand housing as drawn (revision C, or B for the front view's boss holes)."""
    import FreeCAD as App
    import Part

    V = App.Vector
    b = s["block"]
    tap = s["tap_drill"]

    def vertical_edges(shape, test):
        return [e for e in shape.Edges if abs(e.Vertexes[0].Point.x - e.Vertexes[-1].Point.x) < 1e-9
                and abs(e.Vertexes[0].Point.y - e.Vertexes[-1].Point.y) < 1e-9 and test(e.Vertexes[0].Point)]

    def rounded_box(x0, y0, x1, y1, z0, z1, r):
        box = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))
        return box.makeFillet(r, vertical_edges(box, lambda p: True))

    def cyl(d, z0, z1, x=0.0, y=0.0):
        return Part.makeCylinder(d / 2, z1 - z0, V(x, y, z0))

    body = rounded_box(b["x0"], -b["y"], b["x1"], b["y"], 0, b["z"], b["corner_r"])
    body = body.fuse(cyl(s["boss"]["d"], b["z"] - 1, s["boss"]["z1"]))

    # Inclined face at the +X end: through the fold line (x_fold, z = top of block), angle to the front face.
    (fx, fz), (nx, nz), _ = incline_frame(s)
    big = 200.0
    wedge = Part.Face(Part.makePolygon([V(fx, -big, fz), V(fx + big * math.cos(math.radians(s["incline"]["angle"])), -big,
                                                             fz - big * math.sin(math.radians(s["incline"]["angle"]))),
                                        V(fx + big, -big, fz + big), V(fx, -big, fz + big), V(fx, -big, fz)]))
    body = body.cut(wedge.extrude(V(0, 2 * big, 0)))

    cuts = []
    zt = s["boss"]["z1"]
    bore_d = mid(s["bore"])
    cuts.append(cyl(bore_d, s["bore"]["floor_z"], zt + 1))
    c = s["bore"]["chamfer"]
    cuts.append(Part.makeCone(bore_d / 2, bore_d / 2 + c + 1, c + 1, V(0, 0, zt - c)))
    g = s["groove"]
    cuts.append(cyl(g["d"], zt - g["from_front"] - g["w"], zt - g["from_front"]))
    cuts.append(cyl(s["thru"]["d"], -1, s["bore"]["floor_z"] + 0.5))
    cuts.append(cyl(mid(s["pilot"]), -1, s["pilot"]["depth"]))

    holes = dict(s["boss_holes"])
    if rev == "B":
        holes.update(s["boss_holes_rev_b"])
    for a in hole_angles(holes):
        r = holes["pcd"] / 2
        cuts.append(cyl(tap[holes["thread"]], zt - holes["depth"], zt + 1,
                        r * math.cos(math.radians(a)), r * math.sin(math.radians(a))))
    h = s["back_holes"]
    for a in hole_angles(h):
        r = h["pcd"] / 2
        cuts.append(cyl(tap[h["thread"]], -1, h["depth"], r * math.cos(math.radians(a)), r * math.sin(math.radians(a))))
    m = s["mount"]
    for x, y in m["at"].values():
        cuts.append(cyl(m["d"], -1, s["boss"]["z1"] + 1, x, y))
        cuts.append(cyl(m["cb_d"], -1, m["cb_depth"], x, y))
    d = s["dowel"]
    for x, y in d["at"].values():
        cuts.append(cyl(mid(d), -1, d["depth"], x, y))

    p = s["back_pocket"]
    r3 = s["pocket_r"]
    pocket = rounded_box(p["cx"] - p["lx"] / 2, p["cy"] - p["ly"] / 2, p["cx"] + p["lx"] / 2, p["cy"] + p["ly"] / 2,
                         -1, p["depth"], r3)
    isl = s["island"]
    pocket = pocket.cut(cyl(isl["d"], isl["below_a"], p["depth"] + 1, p["cx"], p["cy"]))
    cuts.append(pocket)
    cuts.append(cyl(tap[isl["thread"]], isl["below_a"] - 0.5, isl["below_a"] + isl["depth"], p["cx"], p["cy"]))
    sp = s["side_port"]
    cuts.append(Part.makeCylinder(sp["d"] / 2, b["x1"] + 1 - (p["cx"] + p["lx"] / 2 - 1),
                                  V(p["cx"] + p["lx"] / 2 - 1, 0, sp["z"]), V(1, 0, 0)))

    fp = s["front_pockets"]
    for sy in (1, -1):
        y0, y1 = sorted((sy * fp["rib"] / 2, sy * (fp["rib"] / 2 + fp["ly"])))
        cuts.append(rounded_box(fp["x0"], y0, fp["x0"] + fp["lx"], y1, b["z"] - fp["depth"], b["z"] + 1, r3))

    t = s["top_holes"]
    for x in top_hole_xs(s):
        cuts.append(Part.makeCylinder(tap[t["thread"]] / 2, t["depth"] + 1, V(x, b["y"] + 1, t["z"]), V(0, -1, 0)))
    k = s["keyway"]
    cuts.append(Part.makeBox(k["w"], k["depth"] + 1, b["z"] + 2, V(k["x"] - k["w"] / 2, -b["y"] - 1, -1)))

    sh = s["sensor_holes"]
    for x, y, z in sensor_points(s):
        start = V(x + nx * 1.0, y, z + nz * 1.0)
        cuts.append(Part.makeCylinder(tap[sh["thread"]] / 2, sh["depth"] + 1.0, start, V(-nx, 0, -nz)))

    tool = cuts[0].multiFuse(cuts[1:])
    solid = body.cut(tool).removeSplitter()
    assert solid.isValid() and len(solid.Solids) == 1, (solid.isValid(), len(solid.Solids))
    return solid.Solids[0]


def mirrored(shape):
    """AH-30-R: the mirror image of AH-30-L in the plane X = 0 (note 6)."""
    import FreeCAD as App
    return shape.mirror(App.Vector(0, 0, 0), App.Vector(1, 0, 0))
