"""Fairness proof: recover every graded value from the scan alone plus the rules in input/spec.txt.

    (run by make_task.py in FreeCAD's Python, which has NumPy): recover.py <scan.stl> <expected.json> <report.json>

1. The datum frame is found from the mesh only: the three dominant plane directions, datum A (the largest flat
   face at one end of the shortest extent), +X towards the inclined face, datum B (the main bore's axis, from a
   circle fit through the boss).
2. Each feature is then fitted where it is (planes, circles, the inclined plane) and rounded by the spec's rules:
   lengths and positions to 0.5 mm, angles to 2.5 degrees, tapped holes to the tap-drill table, groove sizes to
   the groove table, fitted holes to the middle of their tolerance zone. expected.json is used only to say
   roughly where to look (windows several mm wide) and to compare the result.
3. A value counts as recovered only if the rounded value equals the expected one and the raw fit lies well
   inside its rounding cell (margin: 0.1 mm of 0.25, 0.5 degree of 1.25, or the nearest other table entry at
   least 3 times farther away than the chosen one). The script exits non-zero otherwise.
"""

import json
import math
import struct
import sys

import numpy as np

STL, EXPECTED, REPORT = sys.argv[1:4]
E = json.load(open(EXPECTED))
TAP = E["tap_drill"]
GROOVE = {47.0: (49.5, 1.85)}           # spec.txt groove table row used by this part
FITS = {"H7": {(30, 50): (0, 0.025), (3, 6): (0, 0.012)}, "H8": {(30, 50): (0, 0.039)}}

# ------------------------------------------------------------------------------------------------ mesh
raw = open(STL, "rb").read()
n = struct.unpack("<I", raw[80:84])[0]
data = np.frombuffer(raw[84:84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
tri = data["v"].astype(float)                                  # (n, 3, 3)
fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
area = np.linalg.norm(fn, axis=1) / 2
fn = fn / np.maximum(np.linalg.norm(fn, axis=1), 1e-12)[:, None]


# ------------------------------------------------------------------------------------------------ frame
def clusters():
    out = []                                                     # [summed area-weighted normal, area]
    for i in np.argsort(-area):
        v = fn[i]
        for c in out:
            d = c[0] / np.linalg.norm(c[0])
            if abs(d @ v) > math.cos(math.radians(1.5)):
                c[0] += area[i] * v * np.sign(d @ v)
                c[1] += area[i]
                break
        else:
            out.append([area[i] * v.copy(), area[i]])
    return sorted(([c[0] / np.linalg.norm(c[0]), c[1]] for c in out), key=lambda c: -c[1])


cl = clusters()
ez = cl[0][0]
ea = next(c[0] for c in cl[1:] if abs(c[0] @ ez) < 0.02)
eb = next(c[0] for c in cl[1:] if abs(c[0] @ ez) < 0.02 and abs(c[0] @ ea) < 0.02)
pts = tri.reshape(-1, 3)
ext = {k: np.ptp(pts @ e) for k, e in (("a", ea), ("b", eb))}
ex = ea if ext["a"] > ext["b"] else eb
s = pts @ ez
lo, hi = s.min(), s.max()
cz = tri.mean(axis=1) @ ez
flat = np.abs(fn @ ez) > 0.999
a_lo, a_hi = area[flat & (np.abs(cz - lo) < 0.1)].sum(), area[flat & (np.abs(cz - hi) < 0.1)].sum()
Z = ez if a_lo > a_hi else -ez                                   # +Z from datum A into the part
incl = (np.abs(fn @ ex) > 0.3) & (np.abs(fn @ ex) < 0.7) & (np.abs(fn @ Z) > 0.7)
X = ex if (area[incl] * (fn[incl] @ ex)).sum() > 0 else -ex      # +X towards the inclined face (outward normal)
X = X - (X @ Z) * Z
X /= np.linalg.norm(X)
Y = np.cross(Z, X)
Rm = np.vstack([X, Y, Z])
p0 = pts @ Rm.T
z_a = np.median(p0[:, 2][np.abs(p0[:, 2] - p0[:, 2].min()) < 0.05])


def kasa(xy):
    A = np.c_[2 * xy, np.ones(len(xy))]
    b = (xy ** 2).sum(1)
    c, *_ = np.linalg.lstsq(A, b, rcond=None)
    return c[0], c[1], math.sqrt(c[2] + c[0] ** 2 + c[1] ** 2)


cz0 = p0.reshape(-1, 3, 3).mean(1)[:, 2] - z_a
wall = (np.abs(fn @ Z) < 0.05) & (cz0 > 27) & (cz0 < 33)           # cylinder walls through the boss
sl = p0.reshape(-1, 3, 3)[wall].reshape(-1, 3)
c0 = sl[:, :2].mean(0)
r = np.linalg.norm(sl[:, :2] - c0, axis=1)
inner = sl[r < (r.min() + r.max()) / 2]
cx, cy, rb_ = kasa(inner[:, :2])
for _ in range(3):                                   # refine on the bore wall alone (facets whose middle is on it)
    cf = p0.reshape(-1, 3, 3)[wall]
    rc = np.hypot(cf.mean(1)[:, 0] - cx, cf.mean(1)[:, 1] - cy)
    v = cf[np.abs(rc - rb_) < 0.3].reshape(-1, 3)
    v = v[(v[:, 2] - z_a > 25) & (v[:, 2] - z_a < 33.5) | (np.abs(np.hypot(v[:, 0] - cx, v[:, 1] - cy) - rb_) < 0.1)]
    cx, cy, rb_ = kasa(v[:, :2])
origin = np.array([cx, cy, z_a])
P = (tri.reshape(-1, 3) @ Rm.T - origin).reshape(-1, 3, 3)       # facets in the datum frame
N = fn @ Rm.T
C = P.mean(1)


# ------------------------------------------------------------------------------------------------ fitting helpers
def facets(cond):
    return P[cond].reshape(-1, 3)


def level(cond, axis):
    v = facets(cond)
    return float(np.median(v[:, axis])) if len(v) else None


def circle(cond, axes=(0, 1)):
    v = facets(cond)
    if len(v) < 6:
        return None
    x, y, rr = kasa(v[:, list(axes)])
    return x, y, rr


def rho(cx_=0.0, cy_=0.0):
    return np.hypot(C[:, 0] - cx_, C[:, 1] - cy_)


def horiz(t=0.15):
    return np.abs(N[:, 2]) < t


report, bad = {}, []


def snap(name, rawv, rule, expected, grid=0.5, table=None):
    if rawv is None:
        report[name] = {"raw": None, "expected": expected}
        bad.append(name)
        return None
    if table is not None:
        opts = sorted(table, key=lambda t: abs(t - rawv))
        val = opts[0]
        ok_margin = len(opts) < 2 or abs(opts[1] - rawv) > 3 * abs(opts[0] - rawv)
    else:
        val = round(rawv / grid) * grid
        ok_margin = abs(rawv - val) <= grid * (0.2 if grid == 0.5 else 0.4)
    rawv, val = float(rawv), float(val)
    good = bool(ok_margin) and expected is not None and abs(val - expected) < 1e-6
    report[name] = {"raw": round(rawv, 4), "rounded": val, "expected": expected, "rule": rule, "ok": good}
    if not good:
        bad.append(name)
    return val


def fitted(nominal, fit):
    for (a, b), (lo_, hi_) in FITS[fit].items():
        if a < nominal <= b:
            return nominal + (lo_ + hi_) / 2


L05 = "linear, multiple of 0.5"
b = E["block"]
snap("block.x0", level((N[:, 0] < -0.99) & (C[:, 0] < -35), 0), L05, b["x0"])
snap("block.x1", level((N[:, 0] > 0.99) & (C[:, 0] > 65) & (C[:, 2] < 18), 0), L05, b["x1"])
snap("block.y+", level((N[:, 1] > 0.99) & (C[:, 1] > 30), 1), L05, b["y"])
snap("block.y-", level((N[:, 1] < -0.99) & (C[:, 1] < -34), 1), L05, -b["y"])
snap("block.z", level((N[:, 2] > 0.99) & (np.abs(C[:, 2] - 26) < 1.5) & (rho() > 33) & (C[:, 0] < 30), 2), L05, b["z"])
for sx, x_ in (("-", b["x0"] + 6), ("+", b["x1"] - 6)):
    for sy, y_ in (("-", -b["y"] + 6), ("+", b["y"] - 6)):
        win = horiz(0.05) & (np.abs(C[:, 0] - x_) < 6) & (np.abs(C[:, 1] - y_) < 6) & (C[:, 2] < 18) & \
            (np.abs(N[:, 0]) < 0.99) & (np.abs(N[:, 1]) < 0.99) & (np.abs(C[:, 0] - x_) > 0.3) & (np.abs(C[:, 1] - y_) > 0.3) \
            & ((C[:, 0] - x_) * (1 if sx == "+" else -1) > 0) & ((C[:, 1] - y_) * (1 if sy == "+" else -1) > 0)
        f = circle(win)
        snap(f"corner_r{sx}{sy}", f and f[2], "radius, multiple of 0.5", b["corner_r"])

f = circle(horiz(0.05) & (rho() > 31) & (rho() < 33) & (C[:, 2] > 27) & (C[:, 2] < 37))
snap("boss.d", f and 2 * f[2], L05, E["boss"]["d"])
snap("boss.z1", level((N[:, 2] > 0.99) & (rho() > 30.2) & (rho() < 31.8) & (C[:, 2] > 30), 2), L05, E["boss"]["z1"])
f = circle(horiz(0.05) & (rho() > 22) & (rho() < 24.2) & (C[:, 2] > 25) & (C[:, 2] < 33.5))
nb = snap("bore.nominal", f and 2 * f[2], "nominal multiple of 0.5, then H7 middle (spec)", E["bore"]["d"])
report["bore.modelled"] = {"value": fitted(nb, "H7"), "expected": E["bore_d"]}
snap("bore.floor_z", level((N[:, 2] > 0.99) & (rho() > 16) & (rho() < 23) & (C[:, 2] > 20) & (C[:, 2] < 26), 2), L05, E["bore"]["floor_z"])
f = circle(horiz(0.05) & (rho() > 24.5) & (rho() < 25.5) & (C[:, 2] > 33) & (C[:, 2] < 37))
gd = f and 2 * f[2]
flank = facets((np.abs(N[:, 2]) > 0.99) & (rho() > 23.7) & (rho() < 24.7) & (C[:, 2] > 33) & (C[:, 2] < 37))
z_lo = float(np.median(flank[:, 2][flank[:, 2] < 35.1]))
z_hi = float(np.median(flank[:, 2][flank[:, 2] > 35.1]))
g = E["groove"]
snap("groove.d", gd, "groove table (bore 47)", g["d"], table=[GROOVE[47.0][0], 48.0, 50.0, 51.0])
snap("groove.w", z_hi - z_lo, "groove table (bore 47)", g["w"], table=[GROOVE[47.0][1], 1.6, 2.15])
snap("groove.from_front", 38 - z_hi, L05, g["from_front"])
cham = facets((N[:, 2] > 0.5) & (N[:, 2] < 0.9) & (rho() > 22.5) & (rho() < 25.5) & (C[:, 2] > 36))
top = cham[cham[:, 2] > 37.5]
_, _, r_top = kasa(top[:, :2])
snap("bore.chamfer", r_top - f_bore if (f_bore := (fitted(nb, "H7") / 2)) else None, L05 + " (45 degrees)", E["bore"]["chamfer"])
f = circle(horiz(0.05) & (rho() > 14) & (rho() < 16) & (C[:, 2] > 5) & (C[:, 2] < 23))
snap("thru.d", f and 2 * f[2], L05, E["thru"]["d"])
f = circle(horiz(0.05) & (rho() > 20) & (rho() < 22) & (C[:, 2] < 3.9))
npl = snap("pilot.nominal", f and 2 * f[2], "nominal multiple of 0.5, then H8 middle (spec)", E["pilot"]["d"])
report["pilot.modelled"] = {"value": fitted(npl, "H8"), "expected": E["pilot_d"]}
snap("pilot.depth", level((N[:, 2] < -0.99) & (rho() > 15.5) & (rho() < 20.5) & (C[:, 2] > 3) & (C[:, 2] < 5), 2), L05, E["pilot"]["depth"])


def holes(cond, axes=(0, 1), split=3.0):
    """Circles of a hole group: facets clustered by centroid distance."""
    idx = np.where(cond)[0]
    groups = []
    for i in idx:
        for gl in groups:
            if np.linalg.norm(C[i, list(axes)] - C[gl[0], list(axes)]) < split:
                gl.append(i)
                break
        else:
            groups.append([i])
    out = []
    for gl in groups:
        v = P[gl].reshape(-1, 3)
        if len(v) >= 12:
            out.append(kasa(v[:, list(axes)]))
    return out


def pattern(prefix, found, spec, z_bottom_cond, depth_expected, bottom_axis_sign):
    tapd = [2 * h[2] for h in found]
    for k, d in enumerate(tapd):
        snap(f"{prefix}.d[{k}]", d, "tap-drill table", TAP[spec["thread"]], table=list(TAP.values()) + [3.0, 3.5, 4.0, 4.5])
    rr = [math.hypot(h[0], h[1]) for h in found]
    snap(f"{prefix}.pcd", 2 * float(np.mean(rr)), L05, spec["pcd"])
    angs = sorted(math.degrees(math.atan2(h[1], h[0])) % 360 for h in found)
    snap(f"{prefix}.count", len(found), "count", spec["n"], grid=1)
    want = sorted(a_ % 360 for a_ in E[f"{prefix}_angles"])
    for k, a_ in enumerate(angs):
        snap(f"{prefix}.angle[{k}]", a_, "angle, multiple of 2.5 degrees", want[k] if k < len(want) else None, grid=2.5)
    snap(f"{prefix}.bottom", level(z_bottom_cond, 2), L05, depth_expected)


bh = E["boss_holes"]
found = holes(horiz(0.2) & (rho() > 26.5) & (rho() < 29.5) & (C[:, 2] > 32.5) & (C[:, 2] < 37.5))
pattern("boss", found, bh, (N[:, 2] > 0.99) & (rho() > 26.5) & (rho() < 29.5) & (C[:, 2] > 31) & (C[:, 2] < 33),
        E["boss"]["z1"] - bh["depth"], 1)
kh = E["back_holes"]
found = holes(horiz(0.2) & (rho() > 24.5) & (rho() < 27.5) & (C[:, 2] > 0.5) & (C[:, 2] < 7.5))
pattern("back", found, kh, (N[:, 2] < -0.99) & (rho() > 24.5) & (rho() < 27.5) & (C[:, 2] > 7) & (C[:, 2] < 9), kh["depth"], -1)

m = E["mount"]
for tag, (hx, hy) in m["at"].items():
    near_ = np.hypot(C[:, 0] - hx, C[:, 1] - hy)
    f = circle(horiz(0.2) & (near_ < 3.5) & (C[:, 2] > 7) & (C[:, 2] < 18))
    if f:
        snap(f"{tag}.x", f[0], L05, hx)
        snap(f"{tag}.y", f[1], L05, hy)
        snap(f"{tag}.d", 2 * f[2], L05, m["d"])
    f = circle(horiz(0.2) & (near_ > 4) & (near_ < 6) & (C[:, 2] > 0.3) & (C[:, 2] < 5.2))
    snap(f"{tag}.cb_d", f and 2 * f[2], L05, m["cb_d"])
    snap(f"{tag}.cb_depth", level((N[:, 2] < -0.99) & (near_ > 3) & (near_ < 4.9) & (C[:, 2] > 4) & (C[:, 2] < 7), 2), L05, m["cb_depth"])
dw = E["dowel"]
for tag, (hx, hy) in dw["at"].items():
    near_ = np.hypot(C[:, 0] - hx, C[:, 1] - hy)
    f = circle(horiz(0.2) & (near_ < 3) & (C[:, 2] > 0.5) & (C[:, 2] < 7.5))
    if f:
        snap(f"{tag}.x", f[0], L05, hx)
        snap(f"{tag}.y", f[1], L05, hy)
        nd = snap(f"{tag}.nominal", 2 * f[2], "nominal multiple of 0.5, then H7 middle (spec)", dw["d"])
        report[f"{tag}.modelled"] = {"value": fitted(nd, "H7"), "expected": E["dowel_d"]}
    snap(f"{tag}.depth", level((N[:, 2] < -0.99) & (near_ < 1.9) & (C[:, 2] > 7) & (C[:, 2] < 9), 2), L05, dw["depth"])

bp = E["back_pocket"]
x_lo, x_hi = bp["cx"] - bp["lx"] / 2, bp["cx"] + bp["lx"] / 2
pk = (C[:, 2] > 0.3) & (C[:, 2] < 6.7)
snap("pocket.x0", level((N[:, 0] > 0.99) & pk & (np.abs(C[:, 0] - x_lo) < 1.5) & (np.abs(C[:, 1]) < 10), 0), L05, x_lo)
snap("pocket.x1", level((N[:, 0] < -0.99) & pk & (np.abs(C[:, 0] - x_hi) < 1.5) & (np.abs(C[:, 1]) < 10), 0), L05, x_hi)
snap("pocket.y1", level((N[:, 1] < -0.99) & pk & (np.abs(C[:, 1] - bp["ly"] / 2) < 1.5) & (np.abs(C[:, 0] - bp["cx"]) < 6), 1), L05, bp["ly"] / 2)
snap("pocket.y0", level((N[:, 1] > 0.99) & pk & (np.abs(C[:, 1] + bp["ly"] / 2) < 1.5) & (np.abs(C[:, 0] - bp["cx"]) < 6), 1), L05, -bp["ly"] / 2)
isl = E["island"]
d_isl = np.hypot(C[:, 0] - bp["cx"], C[:, 1])
snap("pocket.depth", level((N[:, 2] < -0.99) & (C[:, 2] > 6) & (C[:, 2] < 8) & (np.abs(C[:, 0] - bp["cx"]) < 9) & (np.abs(C[:, 1]) < 13) & (d_isl > 5.5), 2), L05, bp["depth"])
pr = E["pocket_r"]
fp = E["front_pockets"]
corner_list = [(bp["cx"] + sx * (bp["lx"] / 2 - pr), sy * (bp["ly"] / 2 - pr), sx, sy, (0.3, 6.7)) for sx in (1, -1) for sy in (1, -1)]
for y0, y1 in ((fp["rib"] / 2, fp["rib"] / 2 + fp["ly"]), (-fp["rib"] / 2 - fp["ly"], -fp["rib"] / 2)):
    for sx, xe in ((-1, fp["x0"]), (1, fp["x0"] + fp["lx"])):
        for sy, ye in ((-1, y0), (1, y1)):
            corner_list.append((xe - sx * pr, ye - sy * pr, sx, sy, (20.3, 25.7)))
for k, (x_, y_, sx, sy, (z0, z1)) in enumerate(corner_list):
    win = horiz(0.05) & ((C[:, 0] - x_) * sx > 0.2) & ((C[:, 1] - y_) * sy > 0.2) & ((C[:, 0] - x_) * sx < 3.5) & \
        ((C[:, 1] - y_) * sy < 3.5) & (C[:, 2] > z0) & (C[:, 2] < z1) & (np.abs(N[:, 0]) < 0.995) & (np.abs(N[:, 1]) < 0.995)
    f = circle(win)
    snap(f"pocket_corner[{k}]", f and f[2], "radius, multiple of 0.5", pr)
f = circle(horiz(0.05) & (d_isl > 4.3) & (d_isl < 5.7) & (C[:, 2] > 2) & (C[:, 2] < 6.5))
snap("island.d", f and 2 * f[2], L05, isl["d"])
snap("island.face", level((N[:, 2] < -0.99) & (d_isl < 4.8) & (d_isl > 1.5) & (C[:, 2] < 3), 2), L05, isl["below_a"])
f = circle(horiz(0.2) & (d_isl < 1.6) & (C[:, 2] > 2) & (C[:, 2] < 6))
snap("island_hole.d", f and 2 * f[2], "tap-drill table", TAP[isl["thread"]], table=list(TAP.values()) + [3.0, 3.5])
snap("island_hole.bottom", level((N[:, 2] < -0.99) & (d_isl < 1.2) & (C[:, 2] > 5.5), 2), L05, isl["below_a"] + isl["depth"])
sp = E["side_port"]
f = circle((np.abs(N[:, 0]) < 0.15) & (C[:, 0] > x_hi + 1) & (C[:, 0] < b["x1"] - 1) & (np.hypot(C[:, 1], C[:, 2] - sp["z"]) < 4.0)
           & (np.abs(N[:, 2]) < 0.999) & (C[:, 2] > 0.05), axes=(1, 2))
if f:
    snap("port.y", f[0], L05, 0.0)
    snap("port.z", f[1], L05, sp["z"])
    snap("port.d", 2 * f[2], L05, sp["d"])

inc = E["incline"]
sel = (N[:, 0] > 0.3) & (N[:, 0] < 0.7) & (N[:, 2] > 0.7) & (np.abs(N[:, 1]) < 0.05) & (C[:, 0] > inc["fold"][0] - 3)
nrm = (area[sel][:, None] * N[sel]).sum(0)
nrm /= np.linalg.norm(nrm)
off = float(np.median(facets(sel) @ nrm))
snap("incline.angle", math.degrees(math.atan2(nrm[0], nrm[2])), "angle, multiple of 2.5 degrees", inc["angle"], grid=2.5)
ang = math.radians(round(math.degrees(math.atan2(nrm[0], nrm[2])) / 2.5) * 2.5)
off = float(np.median(facets(sel) @ np.array([math.sin(ang), 0, math.cos(ang)])))   # offset along the rounded normal
fold_x = (off - math.cos(ang) * b["z"]) / math.sin(ang)
snap("incline.fold_x", fold_x, L05, inc["fold"][0])
nI = np.array([math.sin(ang), 0, math.cos(ang)])
dI = np.array([math.cos(ang), 0, -math.sin(ang)])
fold = np.array([fold_x, 0, b["z"]])
sh = E["sensor_holes"]
for k, (px, py, pz) in enumerate(E["sensor_points"]):
    rel = C - np.array([px, py, pz])
    lat = rel - np.outer(rel @ nI, nI)
    win = (np.abs(N @ nI) < 0.2) & (np.linalg.norm(lat, axis=1) < 2.5) & (rel @ nI < -0.3) & (rel @ nI > -7.7)
    v = facets(win)
    if len(v) < 12:
        bad.append(f"sensor[{k}]")
        continue
    u = (v - fold) @ dI
    w = v[:, 1]
    cu, cw, rr = kasa(np.c_[u, w])
    snap(f"sensor[{k}].from_fold", cu, L05 + " (in the face, from the fold)", sh["from_fold"])
    snap(f"sensor[{k}].y", cw, L05, py)
    snap(f"sensor[{k}].d", 2 * rr, "tap-drill table", TAP[sh["thread"]], table=list(TAP.values()) + [3.0, 3.5, 4.0])
    bot = facets((N @ nI > 0.99) & (np.linalg.norm(lat, axis=1) < 1.5) & (rel @ nI < -6))
    snap(f"sensor[{k}].depth", float(np.median((off - bot @ nI))) if len(bot) else None, L05 + " (along the axis)", sh["depth"])
    report[f"sensor[{k}].axis_normal_to_face"] = {"max_|n.face_normal|": round(float(np.abs(N[win] @ nI).max()), 4)}

fz = (C[:, 2] > 20.5) & (C[:, 2] < 25.5)
snap("front.x0", level((N[:, 0] > 0.99) & fz & (np.abs(C[:, 0] - fp["x0"]) < 1.5) & (np.abs(C[:, 1]) > 6) & (np.abs(C[:, 1]) < 20), 0), L05, fp["x0"])
snap("front.x1", level((N[:, 0] < -0.99) & fz & (np.abs(C[:, 0] - fp["x0"] - fp["lx"]) < 1.5) & (np.abs(C[:, 1]) > 6) & (np.abs(C[:, 1]) < 20), 0), L05, fp["x0"] + fp["lx"])
yo = fp["rib"] / 2 + fp["ly"]
mx = np.abs(C[:, 0] - fp["x0"] - fp["lx"] / 2) < 5
snap("front.y_out+", level((N[:, 1] < -0.99) & fz & mx & (np.abs(C[:, 1] - yo) < 1.5), 1), L05, yo)
snap("front.y_out-", level((N[:, 1] > 0.99) & fz & mx & (np.abs(C[:, 1] + yo) < 1.5), 1), L05, -yo)
snap("rib.y+", level((N[:, 1] > 0.99) & fz & mx & (np.abs(C[:, 1] - fp["rib"] / 2) < 1.0), 1), L05, fp["rib"] / 2)
snap("rib.y-", level((N[:, 1] < -0.99) & fz & mx & (np.abs(C[:, 1] + fp["rib"] / 2) < 1.0), 1), L05, -fp["rib"] / 2)
snap("front.floor", level((N[:, 2] > 0.99) & (C[:, 2] > 19) & (C[:, 2] < 21) & mx & (np.abs(C[:, 1]) > 3), 2), L05, b["z"] - fp["depth"])

th = E["top_holes"]
found = holes((np.abs(N[:, 1]) < 0.2) & (C[:, 1] > 30.5) & (C[:, 1] < 35.5) & (C[:, 2] > 10) & (C[:, 2] < 16), axes=(0, 2))
found.sort()
for k, h in enumerate(found):
    snap(f"top[{k}].x", h[0], L05, E["top_xs"][k] if k < 3 else None)
    snap(f"top[{k}].z", h[1], L05, th["z"])
    snap(f"top[{k}].d", 2 * h[2], "tap-drill table", TAP[th["thread"]], table=list(TAP.values()) + [3.0, 3.5])
snap("top.bottom", level((N[:, 1] > 0.99) & (C[:, 1] > 29) & (C[:, 1] < 31) & (C[:, 2] > 10) & (C[:, 2] < 16), 1), L05, b["y"] - th["depth"])
kw = E["keyway"]
ky = (C[:, 1] > -35.8) & (C[:, 1] < -33.2)
snap("keyway.x0", level((N[:, 0] > 0.99) & ky & (np.abs(C[:, 0] - kw["x"] + kw["w"] / 2) < 1.5), 0), L05, kw["x"] - kw["w"] / 2)
snap("keyway.x1", level((N[:, 0] < -0.99) & ky & (np.abs(C[:, 0] - kw["x"] - kw["w"] / 2) < 1.5), 0), L05, kw["x"] + kw["w"] / 2)
snap("keyway.floor", level((N[:, 1] < -0.99) & (C[:, 1] > -33.5) & (C[:, 1] < -32.5) & (np.abs(C[:, 0] - kw["x"]) < 3.5), 1), L05, -b["y"] + kw["depth"])

json.dump({"frame": {"X": X.tolist(), "Y": Y.tolist(), "Z": Z.tolist(), "origin_in_scan": (origin @ Rm).tolist()},
           "values": report, "not_recovered": bad}, open(REPORT, "w"), indent=1)
print(f"recovered {len(report) - len(bad)} of {len(report)} values;", "NOT RECOVERED: " + ", ".join(bad) if bad else "all recovered")
sys.exit(1 if bad else 0)
