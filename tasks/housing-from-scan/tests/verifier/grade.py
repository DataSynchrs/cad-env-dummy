"""housing-from-scan: the right-hand housing AH-30-R, rebuilt from a scan of AH-30-L and the reverse-engineering spec.

Every check measures one feature (or one property of a feature group) with probes, so that one misreading fails
one check; all checks weigh the same. Sizes are read where the feature is, so a hole of the right size in the
wrong place fails only the position check, and the other way round.

Frames. The candidate is measured as submitted and as its mirror image in the plane X = 0; the frame in which
more features match the design is graded, and ``handedness`` alone records whether that was the mirror image
(the right-hand part the spec asks for). Expected values are those of the scanned left-hand part AH-30-L in its datum frame and live in
expected.json, written from the part's single definition by the task author's make_task.py.

Tolerances: the spec's rules make every value exact (multiples of 0.5 mm and 2.5 degrees, table sizes, fits at
the middle of their zone), so the grader allows only ±0.002 on positions and sizes, ±0.001 on fitted diameters
and ±0.01 on radii: a value taken straight from a fit of the noisy scan, without rounding by the rules, fails.
"""

import json
import math

import FreeCAD as App
import Part

import cadcheck as cc

V = App.Vector
E = json.loads(cc.Context.reference("expected.json").read_text())
POS, SIZE, FIT, RAD = 0.002, 0.002, 0.001, 0.01

CHECKS = [
    "block_outline", "block_corner_radii", "boss", "bearing_bore_dia", "bearing_bore_depth", "ring_groove_dia",
    "ring_groove_position", "bore_entry_chamfer", "through_bore", "motor_pilot_dia", "motor_pilot_depth",
    "boss_holes_pattern", "boss_holes_size_depth", "back_holes_pattern", "back_holes_size_depth",
    "mount_holes_positions", "mount_holes_size", "mount_counterbores", "dowel_positions", "dowel_size_depth",
    "back_pocket_outline", "back_pocket_depth", "pocket_corner_radii", "island", "island_hole", "side_port",
    "inclined_face", "sensor_holes_position", "sensor_holes_axis", "sensor_holes_size_depth",
    "front_pockets_outline", "front_pockets_depth", "rib", "top_holes_positions", "top_holes_size_depth",
    "keyway", "handedness",
]


# ---------------------------------------------------------------------------------------------- probes
def segs(shape, start, end):
    """Material along the segment start-end: merged (from, to) distances from start, or None on a kernel error."""
    hit, error = cc._kernel(lambda: shape.common(Part.makeLine(V(*start), V(*end))))
    if error or hit is None:
        return None
    o = V(*start)
    spans = sorted((min((v.Point - o).Length for v in e.Vertexes), max((v.Point - o).Length for v in e.Vertexes))
                   for e in hit.Edges)
    merged = []
    for a, b in spans:
        if merged and a - merged[-1][1] < 1e-6:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return [(round(a, 5), round(b, 5)) for a, b in merged]


def line(shape, point, axis, lo, hi):
    """Material along the line point + t * axis for t in [lo, hi], as (t0, t1) intervals."""
    p0 = [point[i] + lo * axis[i] for i in range(3)]
    p1 = [point[i] + hi * axis[i] for i in range(3)]
    s = segs(shape, p0, p1)
    return None if s is None else [(round(lo + a, 5), round(lo + b, 5)) for a, b in s]


def gap(shape, point, axis, t, lo=-120.0, hi=120.0):
    """The empty interval of the line through point along axis that contains parameter t, or None."""
    s = line(shape, point, axis, lo, hi)
    if s is None:
        return None
    if any(a <= t <= b for a, b in s):
        return None
    left = max([b for a, b in s if b < t], default=lo)
    right = min([a for a, b in s if a > t], default=hi)
    return (round(left, 4), round(right, 4))


def nearest_gap(shape, point, axis, lo, hi):
    """The empty interval strictly inside (lo, hi) whose middle is nearest to t = 0, or None."""
    s = line(shape, point, axis, lo, hi)
    if s is None:
        return None
    edges = [lo] + [v for ab in s for v in ab] + [hi]
    gaps = [(edges[i], edges[i + 1]) for i in range(0, len(edges), 2) if edges[i + 1] - edges[i] > 1e-6]
    gaps = [g for g in gaps if g[0] > lo + 1e-6 and g[1] < hi - 1e-6]
    return min(gaps, key=lambda g: abs(g[0] + g[1]), default=None)


def first_material(shape, point, axis, lo, hi):
    """Parameter where material first starts along point + t * axis, t from lo to hi."""
    s = line(shape, point, axis, lo, hi)
    return s[0][0] if s else None


def inside(shape, p):
    return shape.isInside(V(*p), 1e-7, True)


def near(a, b, tol):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= tol


def circles(shape, normal, offset):
    """Circular wires of the section by the plane normal . x = offset: list of (centre (x, y, z), diameter)."""
    wires, error = cc._kernel(lambda: shape.slice(V(*normal), offset))
    out = []
    for w in wires or []:
        curves = [e.Curve for e in w.Edges]
        if not curves or not all(c.TypeId == "Part::GeomCircle" for c in curves):
            continue
        c0 = curves[0]
        if all((c.Center - c0.Center).Length < 1e-4 and abs(c.Radius - c0.Radius) < 1e-4 for c in curves) and w.isClosed():
            out.append(((c0.Center.x, c0.Center.y, c0.Center.z), 2 * c0.Radius))
    return out


def match(found, expected, tol):
    """Each expected point matched by a distinct found point within tol (any order)."""
    left = list(found)
    for e in expected:
        best = min(left, key=lambda f: math.dist(f, e), default=None)
        if best is None or math.dist(best, e) > tol:
            return False
        left.remove(best)
    return True


def r3(v):
    return [round(x, 4) for x in v]


# ---------------------------------------------------------------------------------------------- checks
def measure(s):
    """{check: (ok, measured, expected)} for one frame of the candidate, in the datum frame of the left-hand part."""
    out = {}
    b = E["block"]
    zt, zb = E["boss"]["z1"], b["z"]

    x_run = line(s, (0, 20, 10), (1, 0, 0), -60, 90)
    y_run = line(s, (-20, 0, 10), (0, 1, 0), -50, 50)
    z_run = line(s, (-35, 10, 0), (0, 0, 1), -5, 45)
    want = [[(b["x0"], b["x1"])], [(-b["y"], b["y"])], [(0.0, zb)]]
    got = [x_run, y_run, z_run]
    out["block_outline"] = (all(g is not None and len(g) == 1 and near(g[0][0], w[0][0], POS) and near(g[0][1], w[0][1], POS)
                                for g, w in zip(got, want)), got, want)

    r = b["corner_r"]
    d = 1 / math.sqrt(2)
    res = []
    for cx, sx in ((b["x0"] + r, -1), (b["x1"] - r, 1)):
        for cy, sy in ((b["y"] - r, 1), (-b["y"] + r, -1)):
            res.append((inside(s, (cx + sx * (r - RAD) * d, cy + sy * (r - RAD) * d, 10)),
                        inside(s, (cx + sx * (r + RAD) * d, cy + sy * (r + RAD) * d, 10))))
    out["block_corner_radii"] = (all(a and not c for a, c in res), res, [(True, False)] * 4)

    boss_x = line(s, (0, 0, 30), (1, 0, 0), -60, 60)
    boss_top = line(s, (0, 29, 0), (0, 0, 1), -5, 50)
    got = {"x_extent": boss_x and [boss_x[0][0], boss_x[-1][1]], "top_z": boss_top and boss_top[-1][1]}
    ok = bool(boss_x and boss_top) and near(boss_x[0][0], -E["boss"]["d"] / 2, POS) and near(boss_x[-1][1], E["boss"]["d"] / 2, POS) \
        and near(boss_top[-1][1], zt, POS)
    out["boss"] = (ok, got, {"x_extent": [-E["boss"]["d"] / 2, E["boss"]["d"] / 2], "top_z": zt})

    gx, gy = gap(s, (0, 0, 30), (1, 0, 0), 0), gap(s, (0, 0, 30), (0, 1, 0), 0)
    wx, wy = (gx and gx[1] - gx[0]), (gy and gy[1] - gy[0])
    ok = near(wx, E["bore_d"], FIT) and near(wy, E["bore_d"], FIT) and near(gx[0] + gx[1], 0, POS) and near(gy[0] + gy[1], 0, POS)
    out["bearing_bore_dia"] = (ok, {"x": gx, "y": gy}, {"diameter": E["bore_d"], "centre": [0, 0]})

    col = line(s, (20, 0, 0), (0, 0, 1), -5, 50)
    out["bearing_bore_depth"] = (bool(col) and near(col[-1][1], E["bore"]["floor_z"], SIZE), col and col[-1][1],
                                 E["bore"]["floor_z"])
    pilot_depth = col and col[0][0]
    out["motor_pilot_depth"] = (near(pilot_depth, E["pilot"]["depth"], SIZE), pilot_depth, E["pilot"]["depth"])

    g = E["groove"]
    zg1 = zt - g["from_front"]
    zg0 = zg1 - g["w"]
    rr = (E["bore_d"] / 2 + E["bore"]["chamfer"] + g["d"] / 2) / 2
    wall = line(s, (rr, 0, 0), (0, 0, 1), -5, 50)
    grooves = [(wall[i][1], wall[i + 1][0]) for i in range(len(wall) - 1)] if wall else []
    zg = (grooves[-1][0] + grooves[-1][1]) / 2 if grooves else (zg0 + zg1) / 2
    gg = gap(s, (0, 0, zg), (1, 0, 0), 0)
    out["ring_groove_dia"] = (bool(gg) and near(gg[1] - gg[0], g["d"], SIZE), gg and round(gg[1] - gg[0], 4), g["d"])
    ok = bool(wall) and len(wall) >= 2 and near(wall[-2][1], zg0, SIZE) and near(wall[-1][0], zg1, SIZE)
    out["ring_groove_position"] = (ok, wall, {"groove_from_z": zg0, "groove_to_z": zg1})

    ch = E["bore"]["chamfer"]
    radii = []
    for depth in (0.2, 0.5):
        gc = gap(s, (0, 0, zt - depth), (1, 0, 0), 0)
        radii.append(gc and round((gc[1] - gc[0]) / 2, 4))
    r_bore = (gx[1] - gx[0]) / 2 if gx else E["bore_d"] / 2      # the chamfer's leg is measured from the bore as built
    want = [r_bore + ch - 0.2, r_bore + ch - 0.5]
    out["bore_entry_chamfer"] = (all(near(a, w, SIZE) for a, w in zip(radii, want)), radii, want)

    gt = gap(s, (0, 0, 14), (1, 0, 0), 0)
    out["through_bore"] = (bool(gt) and near(gt[1] - gt[0], E["thru"]["d"], SIZE) and near(gt[0] + gt[1], 0, POS),
                           gt, E["thru"]["d"])
    gp = gap(s, (0, 0, 2), (1, 0, 0), 0)
    out["motor_pilot_dia"] = (bool(gp) and near(gp[1] - gp[0], E["pilot_d"], FIT) and near(gp[0] + gp[1], 0, POS),
                              gp and round(gp[1] - gp[0], 4), E["pilot_d"])

    def ring(found, r_lo, r_hi, d_max):
        return [(c, dd) for c, dd in found if r_lo <= math.hypot(c[0], c[1]) <= r_hi and dd < d_max]

    tap = E["tap_drill"]
    bh = E["boss_holes"]
    found = ring(circles(s, (0, 0, 1), zt - 2), bh["pcd"] / 2 - 2, bh["pcd"] / 2 + 2, 5)
    expected = [(bh["pcd"] / 2 * math.cos(math.radians(a)), bh["pcd"] / 2 * math.sin(math.radians(a)), zt - 2) for a in E["boss_angles"]]
    out["boss_holes_pattern"] = (len(found) == len(expected) and match([c for c, _ in found], expected, POS),
                                 [r3(c[:2]) for c, _ in found], [r3(e[:2]) for e in expected])
    depths = [first_material(s, (c[0], c[1], 0), (0, 0, -1), -zt - 5, 0) for c, _ in found]
    depths = [None if t is None else round(-t, 4) for t in depths]
    ok = bool(found) and all(near(dd, tap[bh["thread"]], SIZE) for _, dd in found) and \
        all(near(t, zt - bh["depth"], SIZE) for t in depths)
    out["boss_holes_size_depth"] = (ok, {"diameters": [round(dd, 4) for _, dd in found], "bottom_z": depths},
                                    {"diameter": tap[bh["thread"]], "bottom_z": zt - bh["depth"]})

    k = E["back_holes"]
    found = ring(circles(s, (0, 0, 1), 6.0), k["pcd"] / 2 - 2, k["pcd"] / 2 + 2, 5)
    expected = [(k["pcd"] / 2 * math.cos(math.radians(a)), k["pcd"] / 2 * math.sin(math.radians(a)), 6) for a in E["back_angles"]]
    out["back_holes_pattern"] = (len(found) == len(expected) and match([c for c, _ in found], expected, POS),
                                 [r3(c[:2]) for c, _ in found], [r3(e[:2]) for e in expected])
    depths = [first_material(s, (c[0], c[1], 0), (0, 0, 1), -5, 30) for c, _ in found]
    ok = bool(found) and all(near(dd, tap[k["thread"]], SIZE) for _, dd in found) and all(near(t, k["depth"], SIZE) for t in depths)
    out["back_holes_size_depth"] = (ok, {"diameters": [round(dd, 4) for _, dd in found], "depths": depths},
                                    {"diameter": tap[k["thread"]], "depth": k["depth"]})

    m = E["mount"]
    found = [(c, dd) for c, dd in circles(s, (0, 0, 1), 12.0) if 4.5 < dd < 7.5]
    expected = [(x, y, 12.0) for x, y in m["at"].values()]
    out["mount_holes_positions"] = (len(found) == 4 and match([c for c, _ in found], expected, POS),
                                    [r3(c[:2]) for c, _ in found], [list(v) for v in m["at"].values()])
    thru = [line(s, (c[0], c[1], 0), (0, 0, 1), -5, 50) for c, _ in found]
    ok = bool(found) and all(near(dd, m["d"], SIZE) for _, dd in found) and all(t == [] for t in thru)
    out["mount_holes_size"] = (ok, {"diameters": [round(dd, 4) for _, dd in found], "material_on_axis": thru},
                               {"diameter": m["d"], "material_on_axis": []})
    found_cb = [(c, dd) for c, dd in circles(s, (0, 0, 1), m["cb_depth"] / 2) if 8 < dd < 12]
    near_mount = [(c, dd) for c, dd in found_cb if any(math.dist(c[:2], h) <= 2 for h in m["at"].values())]
    floor = [first_material(s, (c[0] + (m["d"] + m["cb_d"]) / 4, c[1], 0), (0, 0, 1), -5, 30) for c, _ in near_mount]
    ok = len(near_mount) == 4 and match([c for c, _ in near_mount], [(x, y, m["cb_depth"] / 2) for x, y in m["at"].values()], POS) \
        and all(near(dd, m["cb_d"], SIZE) for _, dd in near_mount) and all(near(t, m["cb_depth"], SIZE) for t in floor)
    out["mount_counterbores"] = (ok, {"centres": [r3(c[:2]) for c, _ in near_mount], "diameters": [round(dd, 4) for _, dd in near_mount],
                                      "depths": floor}, {"diameter": m["cb_d"], "depth": m["cb_depth"]})

    dw = E["dowel"]
    found = [(c, dd) for c, dd in circles(s, (0, 0, 1), 6.0) if 3.5 < dd < 4.5]
    expected = [(x, y, 6.0) for x, y in dw["at"].values()]
    out["dowel_positions"] = (len(found) == 2 and match([c for c, _ in found], expected, POS),
                              [r3(c[:2]) for c, _ in found], [list(v) for v in dw["at"].values()])
    depths = [first_material(s, (c[0], c[1], 0), (0, 0, 1), -5, 30) for c, _ in found]
    ok = bool(found) and all(near(dd, E["dowel_d"], FIT) for _, dd in found) and all(near(t, dw["depth"], SIZE) for t in depths)
    out["dowel_size_depth"] = (ok, {"diameters": [round(dd, 4) for _, dd in found], "depths": depths},
                               {"diameter": E["dowel_d"], "depth": dw["depth"]})

    bp = E["back_pocket"]
    x_lo, x_hi = bp["cx"] - bp["lx"] / 2, bp["cx"] + bp["lx"] / 2
    gpx = gap(s, (0, bp["ly"] / 2 - 5, 3), (1, 0, 0), bp["cx"])
    gpy = gap(s, (x_hi - 4, 0, 3), (0, 1, 0), 0)
    ok = bool(gpx and gpy) and near(gpx[0], x_lo, POS) and near(gpx[1], x_hi, POS) and near(gpy[0], -bp["ly"] / 2, POS) \
        and near(gpy[1], bp["ly"] / 2, POS)
    out["back_pocket_outline"] = (ok, {"x": gpx, "y": gpy}, {"x": [x_lo, x_hi], "y": [-bp["ly"] / 2, bp["ly"] / 2]})
    fl = first_material(s, (x_lo + 2, bp["ly"] / 2 - 7, 0), (0, 0, 1), -5, 30)
    out["back_pocket_depth"] = (near(fl, bp["depth"], SIZE), fl, bp["depth"])

    pr = E["pocket_r"]
    corners = []
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        cx = bp["cx"] + sx * (bp["lx"] / 2 - pr)
        cy = sy * (bp["ly"] / 2 - pr)
        corners.append((cx, cy, 3.0, sx, sy))
    fp = E["front_pockets"]
    for y0, y1 in ((fp["rib"] / 2, fp["rib"] / 2 + fp["ly"]), (-fp["rib"] / 2 - fp["ly"], -fp["rib"] / 2)):
        for sx, xe in ((-1, fp["x0"]), (1, fp["x0"] + fp["lx"])):
            for sy, ye in ((-1, y0), (1, y1)):
                corners.append((xe - sx * pr, ye - sy * pr, zb - fp["depth"] / 2, sx, sy))
    res = [(not inside(s, (cx + sx * (pr - RAD) * d, cy + sy * (pr - RAD) * d, z)),
            inside(s, (cx + sx * (pr + RAD) * d, cy + sy * (pr + RAD) * d, z))) for cx, cy, z, sx, sy in corners]
    out["pocket_corner_radii"] = (all(a and c for a, c in res), res, [(True, True)] * len(res))

    isl = E["island"]
    left = gap(s, (0, 0, 4), (1, 0, 0), x_lo + 1)
    right = gap(s, (0, 0, 4), (1, 0, 0), x_hi - 1)
    top = first_material(s, (bp["cx"] - isl["d"] / 4 - 0.6, 0, 0), (0, 0, 1), -5, 30)
    ok = bool(left and right) and near(left[1], bp["cx"] - isl["d"] / 2, POS) and near(right[0], bp["cx"] + isl["d"] / 2, POS) \
        and near(top, isl["below_a"], SIZE)
    out["island"] = (ok, {"edges_x": [left and left[1], right and right[0]], "face_z": top},
                     {"edges_x": [bp["cx"] - isl["d"] / 2, bp["cx"] + isl["d"] / 2], "face_z": isl["below_a"]})
    found = [(c, dd) for c, dd in circles(s, (0, 0, 1), isl["below_a"] + 1) if dd < 5 and math.dist(c[:2], (bp["cx"], 0)) < 3]
    hd = first_material(s, (found[0][0][0], found[0][0][1], 0), (0, 0, 1), -5, 30) if found else None
    ok = len(found) == 1 and near(found[0][1], tap[isl["thread"]], SIZE) and near(math.dist(found[0][0][:2], (bp["cx"], 0)), 0, POS) \
        and near(hd, isl["below_a"] + isl["depth"], SIZE)
    out["island_hole"] = (ok, {"holes": [(r3(c[:2]), round(dd, 4)) for c, dd in found], "bottom_z": hd},
                          {"centre": [bp["cx"], 0], "diameter": tap[isl["thread"]], "bottom_z": isl["below_a"] + isl["depth"]})

    sp = E["side_port"]
    xp = (x_hi + b["x1"]) / 2 + 1
    gy_ = gap(s, (xp, 0, sp["z"]), (0, 1, 0), 0)
    gz_ = gap(s, (xp, 0, 0), (0, 0, 1), sp["z"])
    gx_ = gap(s, (0, 0, sp["z"]), (1, 0, 0), xp)
    ok = bool(gy_ and gz_ and gx_) and near(gy_[1] - gy_[0], sp["d"], SIZE) and near(gy_[0] + gy_[1], 0, POS) \
        and near(gz_[0], sp["z"] - sp["d"] / 2, SIZE) and near(gz_[1], sp["z"] + sp["d"] / 2, SIZE) \
        and gx_[0] <= x_hi + POS and gx_[1] >= b["x1"] - POS
    out["side_port"] = (ok, {"y": gy_, "z": gz_, "x": gx_},
                        {"diameter": sp["d"], "centre_z": sp["z"], "from_pocket_to_end_face": [x_hi, b["x1"]]})

    inc = E["incline"]
    fx, fz = inc["fold"]
    nx, nz = inc["normal"]
    dx, dz = inc["down"]
    tops, want = [], []
    for x in (fx - 1, fx + 2, fx + 6, b["x1"] - 2):
        c = line(s, (x, -8, 0), (0, 0, 1), -5, 50)
        tops.append(c and c[-1][1])
        want.append(zb if x <= fx else zb - (x - fx) * math.tan(math.radians(inc["angle"])))
    out["inclined_face"] = (all(near(a, w, SIZE) for a, w in zip(tops, want)), tops, [round(w, 4) for w in want])

    sh = E["sensor_holes"]
    entries, axes, sizes, depth = [], [], [], []
    for px, py, pz in E["sensor_points"]:
        def centre_at(depth_below):
            """Hole centre and chord across Y in the plane parallel to the face, depth_below under it."""
            q = (px - nx * depth_below, py, pz - nz * depth_below)
            gb = nearest_gap(s, q, (dx, 0, dz), -6, 6)
            if not gb:
                return None, None
            cs = (gb[0] + gb[1]) / 2
            q = (q[0] + cs * dx, py, q[2] + cs * dz)
            ga = nearest_gap(s, q, (0, 1, 0), -6, 6)
            if not ga:
                return None, None
            return (q[0], py + (ga[0] + ga[1]) / 2, q[2]), ga[1] - ga[0]
        c0, w0 = centre_at(0.05)
        c1, w1 = centre_at(5.0)
        entries.append(c0 and r3(c0))
        axes.append(round(math.dist(c0, (c1[0] + nx * 4.95, c1[1], c1[2] + nz * 4.95)), 4) if c0 and c1 else None)
        if c0 and c1:
            ax = [c1[i] - c0[i] for i in range(3)]
            n = math.sqrt(sum(a * a for a in ax))
            ax = [a / n for a in ax]
            start = [c0[i] - 0.05 * ax[i] for i in range(3)]
            fm = first_material(s, start, ax, 0, 30)
            depth.append(None if fm is None else round(fm, 4))
        else:
            depth.append(None)
        sizes.append(w0 and round(w0, 4))
    at_005 = [[p[0] - 0.05 * nx, p[1], p[2] - 0.05 * nz] for p in E["sensor_points"]]   # entry centre, 0.05 under the face
    out["sensor_holes_position"] = (all(c and math.dist(c, p) <= POS for c, p in zip(entries, at_005)),
                                    entries, E["sensor_points"])
    out["sensor_holes_axis"] = (all(a is not None and a <= POS for a in axes), {"offset_from_face_normal_at_5mm": axes}, 0.0)
    out["sensor_holes_size_depth"] = (all(near(w, tap[sh["thread"]], SIZE) for w in sizes) and all(near(t, sh["depth"], SIZE) for t in depth),
                                      {"diameters": sizes, "depths_along_axis": depth}, {"diameter": tap[sh["thread"]], "depth": sh["depth"]})

    zm = zb - fp["depth"] / 2
    xm = fp["x0"] + fp["lx"] / 2
    yu, yl = fp["rib"] / 2 + fp["ly"] / 2, -fp["rib"] / 2 - fp["ly"] / 2
    gxu = gap(s, (0, yu, zm), (1, 0, 0), xm)
    gxl = gap(s, (0, yl, zm), (1, 0, 0), xm)
    gyu = gap(s, (xm, 0, zm), (0, 1, 0), yu)
    gyl = gap(s, (xm, 0, zm), (0, 1, 0), yl)
    xe = [fp["x0"], fp["x0"] + fp["lx"]]
    ye = fp["rib"] / 2 + fp["ly"]
    ok = bool(gxu and gxl and gyu and gyl) and all(near(g_[0], xe[0], POS) and near(g_[1], xe[1], POS) for g_ in (gxu, gxl)) \
        and near(gyu[1], ye, POS) and near(gyl[0], -ye, POS)
    out["front_pockets_outline"] = (ok, {"x": [gxu, gxl], "y_outer": [gyu and gyu[1], gyl and gyl[0]]},
                                    {"x": xe, "y_outer": [ye, -ye]})
    fl = [line(s, (fp["x0"] + 4, y, 0), (0, 0, 1), -5, 50) for y in (yu, yl)]
    fl = [c and c[-1][1] for c in fl]
    out["front_pockets_depth"] = (all(near(f, zb - fp["depth"], SIZE) for f in fl), fl, zb - fp["depth"])
    ok = inside(s, (xm, 0, zm)) and bool(gyu and gyl) and near(gyu[0], fp["rib"] / 2, POS) and near(gyl[1], -fp["rib"] / 2, POS)
    out["rib"] = (ok, {"rib_faces_y": [gyl and gyl[1], gyu and gyu[0]]}, {"rib_faces_y": [-fp["rib"] / 2, fp["rib"] / 2]})

    th = E["top_holes"]
    found = [(c, dd) for c, dd in circles(s, (0, 1, 0), b["y"] - 3) if dd < 5]
    expected = [(x, b["y"] - 3, th["z"]) for x in E["top_xs"]]
    out["top_holes_positions"] = (len(found) == 3 and match([c for c, _ in found], expected, POS),
                                  sorted(r3((c[0], c[2])) for c, _ in found), [[x, th["z"]] for x in E["top_xs"]])
    depths = [first_material(s, (c[0], b["y"] + 5, c[2]), (0, -1, 0), 0, 30) for c, _ in found]
    depths = [None if t is None else round(t - 5, 4) for t in depths]
    ok = bool(found) and all(near(dd, tap[th["thread"]], SIZE) for _, dd in found) and all(near(t, th["depth"], SIZE) for t in depths)
    out["top_holes_size_depth"] = (ok, {"diameters": [round(dd, 4) for _, dd in found], "depths": depths},
                                   {"diameter": tap[th["thread"]], "depth": th["depth"]})

    kw = E["keyway"]
    yk = -b["y"] + kw["depth"] / 2
    gk = gap(s, (0, yk, 13), (1, 0, 0), kw["x"])
    kd = first_material(s, (kw["x"], -b["y"] - 5, 13), (0, 1, 0), 0, 30)
    run = line(s, (kw["x"], yk, 0), (0, 0, 1), -5, 50)
    ok = bool(gk) and near(gk[0], kw["x"] - kw["w"] / 2, POS) and near(gk[1], kw["x"] + kw["w"] / 2, POS) \
        and near(kd and kd - 5, kw["depth"], SIZE) and run == []
    out["keyway"] = (ok, {"x": gk, "depth": kd and round(kd - 5, 4), "material_along_z": run},
                     {"x": [kw["x"] - kw["w"] / 2, kw["x"] + kw["w"] / 2], "depth": kw["depth"], "material_along_z": []})
    return out


def grade(ctx):
    shape = cc.result_shape(cc.open_document(ctx.output("housing_rh.FCStd")))
    cc.solid_checks(ctx, shape)
    ctx.gate()
    solid = shape.Solids[0] if shape.ShapeType != "Solid" else shape
    mirrored = solid.mirror(V(0, 0, 0), V(1, 0, 0))
    as_mirror, as_given = measure(mirrored), measure(solid)
    passes = [sum(bool(v[0]) for v in m.values()) for m in (as_mirror, as_given)]
    right_hand = passes[0] >= passes[1]
    chosen = as_mirror if right_hand else as_given
    for name in CHECKS[:-1]:
        ok, measured, expected = chosen[name]
        ctx.check(name, bool(ok), measured=measured, expected=expected,
                  message="as designed" if ok else "not the design value the scan and the spec give")
    ctx.check("handedness", right_hand, measured={"features_matching": {"mirrored_in_x0": passes[0], "as_submitted": passes[1]}},
              expected="right-hand part AH-30-R (spec: what to deliver)",
              message="right-hand part" if right_hand else "the left-hand part as scanned (or a mirrored one)")


cc.main(grade)
