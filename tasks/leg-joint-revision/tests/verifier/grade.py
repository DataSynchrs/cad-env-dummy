"""leg-joint-revision: change note CN-047 on the knee joint KJ-100 (bearings 6001 -> 6201), graded per part,
per fit, per stack and per untouched feature.

The candidate is one FreeCAD document with one visible object per part instance, labelled with the Rev A STEP
file stem (neutral names; expected.json maps them to roles), assembled in the frame of the housing's file; the
grader moves it into the joint's canonical frame with the housing's known pose. The two bearings, and the four
screws, may take their places in any order. Every check measures one thing so that one mistake fails one check, and all checks weigh the same:
- changed parts: each revised size (fit sizes at the middle of their zone, rule sizes from the bearing table),
  each spacer's length and place in its stack, each bearing's model and place;
- untouched features: each revised part compared with Rev A outside the region the change may touch, and each
  part that must not change compared with Rev A whole;
- assembly: no part occupies another's space, except the designed journal fit in the bearing bores.
Expected values come from expected.json (written by the task author's make_task.py from the joint's single
definition); Rev A and the library bearing are the inputs themselves.
"""

import json
import math

import FreeCAD as App
import Part

import cadcheck as cc

V = App.Vector
E = json.loads(cc.Context.reference("expected.json").read_text())
FIT, POS, VOL = 0.002, 0.01, 0.5

CHECKS = [
    "items_complete", "housing_bore", "housing_land", "housing_unchanged_elsewhere", "shaft_shoulder",
    "shaft_unchanged_elsewhere", "bearing_a", "bearing_b", "outer_spacer_length", "outer_spacer_od",
    "outer_spacer_id", "outer_spacer_position", "inner_spacer_length", "inner_spacer_od", "inner_spacer_bore",
    "inner_spacer_position", "cover_spigot", "cover_unchanged_elsewhere", "circlip_unchanged", "screws_unchanged",
    "no_interference",
]


def segs(shape, start, end):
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


def radial(shape, z):
    """Material along the +X ray from the axis at height z, as (r0, r1) intervals."""
    return segs(shape, (0, 0, z), (60, 0, z)) if shape else None


def axial(shape, r):
    """Material along Z at radius r (on +X), as (z0, z1) intervals."""
    s = segs(shape, (r, 0, -20), (r, 0, 60)) if shape else None
    return None if s is None else [(round(a - 20, 5), round(b - 20, 5)) for a, b in s]


def near(a, b, tol):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= tol


def diff_volume(a, b, mask=None):
    """(volume in a not in b, volume in b not in a), outside the mask."""
    def vol(x, y):
        r = x.cut(y)
        if mask is not None:
            r = r.cut(mask)
        return r.Volume
    va, e1 = cc._kernel(vol, a, b)
    vb, e2 = cc._kernel(vol, b, a)
    return (None if e1 else round(va, 4), None if e2 else round(vb, 4))


def same(a, b, mask=None):
    if a is None:
        return False, "missing"
    d = diff_volume(a, b, mask)
    return d[0] is not None and d[1] is not None and d[0] <= VOL and d[1] <= VOL, {"extra_mm3": d[0], "missing_mm3": d[1]}


def ring(r0, r1, z0, z1):
    c = Part.makeCylinder(r1, z1 - z0, V(0, 0, z0))
    return c.cut(Part.makeCylinder(r0, z1 - z0 + 2, V(0, 0, z0 - 1))) if r0 > 0 else c


def zspan(shape):
    return [round(shape.BoundBox.ZMin, 4), round(shape.BoundBox.ZMax, 4)] if shape else None


def grade(ctx):
    doc = cc.open_document(ctx.output("knee_joint_rev_b.FCStd"))
    names = E["names"]                                   # file stem -> role
    to_canonical = App.Matrix(*E["housing_pose"]["matrix"]).inverse()
    found, labels = {}, []
    for obj in cc.result_objects(doc):
        shape, error = cc._kernel(Part.getShape, obj)
        labels.append(obj.Label)
        if error or shape is None or shape.isNull():
            continue
        solids = shape.Solids
        if obj.Label in names and len(solids) == 1 and solids[0].isValid() and obj.Label not in found:
            solid = solids[0].copy()
            solid.transformShape(to_canonical)           # the housing's file frame -> the joint's canonical frame
            found[obj.Label] = solid
    ok = sorted(labels) == sorted(names) and len(found) == len(names)
    ctx.check("items_complete", ok, measured=sorted(labels), expected=sorted(names),
              message="one valid solid per part instance" if ok else "instances missing, duplicated, extra or not one valid solid")
    roles = sorted(set(names.values()))
    rev_a = {r_: Part.read(str(cc.Context.input(f"input/parts/{r_}.step"))) for r_ in roles}
    lib = Part.read(str(cc.Context.input("input/library/bearing_6201.step")))
    by_role = {}
    for stem, role in names.items():
        if stem in found:
            by_role.setdefault(role.rstrip("_1234abcd") if role.startswith(("bearing", "screw")) else role, []).append(found[stem])

    def g(role):
        got = by_role.get(role)
        return got[0] if got else None

    seat, z1 = E["seat_z"], E["housing_z1"]
    d, D, B, r = E["bearing"]

    h = g("housing")
    run = radial(h, (seat + z1) / 2)
    bore = run and run[0][0] * 2
    step = axial(h, (E["housing_land"] / 2 + E["housing_bore"] / 2) / 2)
    ok = near(bore, E["housing_bore"], FIT) and bool(step) and len(step) == 1 and near(step[0][0], 0, POS) and near(step[0][1], seat, POS)
    ctx.check("housing_bore", ok, measured={"diameter": bore, "shoulder_material_z": step},
              expected={"diameter": E["housing_bore"], "seat_from_z": seat})
    run = radial(h, seat / 2)
    land = run and run[0][0] * 2
    ctx.check("housing_land", near(land, E["housing_land"], POS), measured=land, expected=E["housing_land"])
    mask = Part.makeCylinder(E["housing_bore"] / 2 + 0.3, z1 + 2, V(0, 0, -1))
    ok, m = same(h, rev_a["housing"], mask)
    ctx.check("housing_unchanged_elsewhere", ok, measured=m, expected="Rev A outside the bore and land")

    s = g("shaft")
    zs = E["shoulder_z"]
    run = radial(s, (zs[0] + zs[1]) / 2)
    sh = run and run[0][1] * 2
    col = axial(s, E["shaft_shoulder"] / 2 - 0.2)
    ok = near(sh, E["shaft_shoulder"], POS) and bool(col) and near(col[0][1], zs[1], POS)
    ctx.check("shaft_shoulder", ok, measured={"diameter": sh, "shoulder_face_z": col and col[0][1]},
              expected={"diameter": E["shaft_shoulder"], "shoulder_face_z": zs[1]})
    mask = ring(0, E["shaft_shoulder"] / 2 + 0.3, zs[0] + 0.01, zs[1])
    ok, m = same(s, rev_a["shaft"], mask)
    ctx.check("shaft_unchanged_elsewhere", ok, measured=m, expected="Rev A outside the shoulder")

    bearings = list(by_role.get("bearing", []))          # the two bearing instances, in either place
    for name, z0 in (("bearing_a", E["bearing_a_z"]), ("bearing_b", E["bearing_b_z"])):
        want = lib.translated(V(0, 0, z0))
        scored = [(same(b_, want), b_) for b_ in bearings]
        hit = next(((m, b_) for (ok_, m), b_ in scored if ok_), None)
        if hit:
            bearings.remove(hit[1])
        best = hit[0] if hit else (scored[0][0][1] if scored else "missing")
        ctx.check(name, hit is not None, measured={"model_difference": best, "z_spans": [zspan(b_) for _, b_ in scored]},
                  expected={"model": "library 6201", "z": [z0, z0 + B]})

    for label, key in (("outer_spacer", "outer_spacer"), ("inner_spacer", "inner_spacer")):
        p, e = g(label), E[key]
        span = zspan(p)
        ctx.check(f"{label}_length", bool(span) and near(span[1] - span[0], e["len"], POS),
                  measured=span and round(span[1] - span[0], 4), expected=e["len"])
        ctx.check(f"{label}_position", bool(span) and near(span[0], e["z0"], POS), measured=span and span[0], expected=e["z0"],
                  message="placed against bearing A")
        mid_z = (span[0] + span[1]) / 2 if span else 0
        run = radial(p, mid_z)
        inner, outer = (run[0][0] * 2, run[-1][1] * 2) if run else (None, None)
        if label == "outer_spacer":
            ctx.check("outer_spacer_od", near(outer, e["od"], FIT), measured=outer, expected=e["od"])
            ctx.check("outer_spacer_id", near(inner, e["id"], POS), measured=inner, expected=e["id"])
        else:
            ctx.check("inner_spacer_od", near(outer, e["od"], POS), measured=outer, expected=e["od"])
            ctx.check("inner_spacer_bore", near(inner, e["bore"], FIT), measured=inner, expected=e["bore"])

    c = g("cover")
    sz = E["spigot_z"]
    run = radial(c, (sz[0] + sz[1]) / 2)
    sp = run and run[-1][1] * 2
    col = axial(c, E["cover_spigot"] / 2 - 0.3)
    ok = near(sp, E["cover_spigot"], FIT) and bool(col) and near(col[0][0], sz[0], POS)
    ctx.check("cover_spigot", ok, measured={"diameter": sp, "spigot_end_z": col and col[0][0]},
              expected={"diameter": E["cover_spigot"], "spigot_end_z": sz[0]})
    mask = ring(0, max(E["cover_spigot"], E["rev_a"]["cover_spigot"]) / 2 + 0.3, sz[0] - 0.01, sz[1])
    ok, m = same(c, rev_a["cover"], mask)
    ctx.check("cover_unchanged_elsewhere", ok, measured=m, expected="Rev A apart from the spigot's outside diameter")

    ok, m = same(g("circlip"), rev_a["circlip"])
    ctx.check("circlip_unchanged", ok, measured=m, expected="Rev A")
    screws, res = list(by_role.get("screw", [])), []
    for k in range(1, 5):                                # each Rev A screw place taken by one screw, in any order
        want = rev_a[f"screw_{k}"]
        hit = next((sc for sc in screws if same(sc, want)[0]), None)
        if hit is not None:
            screws.remove(hit)
        res.append((hit is not None, f"screw place {k}: " + ("taken" if hit is not None else "no matching screw")))
    ctx.check("screws_unchanged", len(res) == 4 and all(ok_ for ok_, _ in res), measured=[m for _, m in res], expected="Rev A")

    over = []
    present = [(stem, names[stem]) for stem in names if stem in found]
    for i, (a_, ra) in enumerate(present):
        for b_, rb in present[i + 1:]:
            sa, sb = found[a_], found[b_]
            if not sa.BoundBox.intersect(sb.BoundBox):
                continue
            v, err = cc._kernel(lambda: sa.common(sb).Volume)
            journal_fit = {ra.split("_")[0], rb.split("_")[0]} == {"shaft", "bearing"}
            allowed = 2.0 if journal_fit else 0.01
            if err or v > allowed:
                over.append([a_, b_, None if err else round(v, 4)])
    ctx.check("no_interference", not over and len(present) == len(names), measured=over,
              expected="no overlaps but the journal fits in the bearing bores",
              message="no part occupies another's space" if not over else "parts overlap")


cc.main(grade)
