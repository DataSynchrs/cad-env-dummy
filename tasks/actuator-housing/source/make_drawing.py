"""Draw the AH-30-L drawing set (three A2 sheets, SVG) from housing.py. Runs in FreeCAD (cad-run), see make_task.py.

Views are projected from the solid itself (TechDraw.projectEx), so outlines always match the model; dimensions,
callouts and tables are placed here from the same SPEC values. Third-angle projection, hidden lines not shown.
The front view is projected from the revision-B solid (boss holes not redrawn, note 7); every other view from
the current revision C solid.
"""

import math
import os
import sys

import FreeCAD as App
import Part
import TechDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import housing  # noqa: E402

V = App.Vector
S = housing.SPEC
TAP = S["tap_drill"]
W_PAGE, H_PAGE = 594.0, 420.0
FONT = "font-family:Arial,Helvetica,sans-serif"
TXT = 3.5


def fmt(v):
    return f"{v:g}"


class Sheet:
    def __init__(self, number, total):
        self.out = []
        self.number, self.total = number, total
        self.defs = []
        self.clip_id = 0

    def add(self, s):
        self.out.append(s)

    def line(self, p, q, cls="thin"):
        self.add(f'<line x1="{p[0]:.3f}" y1="{p[1]:.3f}" x2="{q[0]:.3f}" y2="{q[1]:.3f}" class="{cls}"/>')

    def poly(self, pts, cls="vis"):
        d = " ".join(f"{x:.3f},{y:.3f}" for x, y in pts)
        self.add(f'<polyline points="{d}" class="{cls}"/>')

    def text(self, x, y, s, size=TXT, anchor="middle", weight="normal", rotate=None, cls=""):
        tr = f' transform="rotate({rotate:.2f} {x:.3f} {y:.3f})"' if rotate is not None else ""
        s = s.replace("&", "&amp;").replace("<", "&lt;")
        self.add(f'<text x="{x:.3f}" y="{y:.3f}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}"'
                 f' style="{FONT}"{tr}>{s}</text>')

    def arrow(self, tip, direction, length=3.0, width=1.0):
        dx, dy = direction
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        bx, by = tip[0] - dx * length, tip[1] - dy * length
        px, py = -dy * width / 2, dx * width / 2
        self.add(f'<polygon points="{tip[0]:.3f},{tip[1]:.3f} {bx + px:.3f},{by + py:.3f} {bx - px:.3f},{by - py:.3f}"'
                 ' class="arrow"/>')

    def svg(self):
        style = (".vis{stroke:#000;stroke-width:0.5;fill:none;stroke-linecap:round;stroke-linejoin:round}"
                 ".thin{stroke:#000;stroke-width:0.22;fill:none}"
                 ".centre{stroke:#000;stroke-width:0.2;fill:none;stroke-dasharray:6 1.2 1 1.2}"
                 ".cut{stroke:#000;stroke-width:0.6;fill:none;stroke-dasharray:8 1.5 1.5 1.5}"
                 ".frame{stroke:#000;stroke-width:0.7;fill:none}"
                 ".arrow{fill:#000;stroke:none}"
                 ".hatch{fill:url(#hatch);stroke:none}")
        defs = ('<pattern id="hatch" patternUnits="userSpaceOnUse" width="2" height="2" patternTransform="rotate(45)">'
                '<line x1="0" y1="0" x2="0" y2="2" stroke="#000" stroke-width="0.18"/></pattern>' + "".join(self.defs))
        body = "\n".join(self.out)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W_PAGE}mm" height="{H_PAGE}mm" '
                f'viewBox="0 0 {W_PAGE} {H_PAGE}">\n<style>{style}</style>\n<defs>{defs}</defs>\n'
                f'<rect x="0" y="0" width="{W_PAGE}" height="{H_PAGE}" fill="#fff"/>\n{body}\n</svg>\n')


class View:
    """A projection: model point -> (u, v, w) by rows of a rotation, then page = origin + scale * (u, -v)."""

    def __init__(self, sheet, rows, scale, origin):
        self.sh, self.rows, self.k, self.o = sheet, rows, scale, origin

    def uvw(self, p):
        return tuple(sum(r[i] * p[i] for i in range(3)) for r in self.rows)

    def pg(self, p):
        u, v, _ = self.uvw(p)
        return (self.o[0] + self.k * u, self.o[1] - self.k * v)

    def pg_uv(self, u, v):
        return (self.o[0] + self.k * u, self.o[1] - self.k * v)

    def matrix(self):
        m = App.Matrix()
        (m.A11, m.A12, m.A13), (m.A21, m.A22, m.A23), (m.A31, m.A32, m.A33) = self.rows
        return m

    def transformed(self, shape):
        t = shape.copy()
        t.transformShape(self.matrix())
        return t

    def draw_edges(self, edges, cls="vis", clip=None):
        for e in edges:
            pts = [self.pg_uv(p.x, p.y) for p in e.discretize(Deflection=0.004)]
            if len(pts) > 1:
                self.sh.poly(pts, cls) if clip is None else self.sh.add(
                    f'<polyline points="{" ".join(f"{x:.3f},{y:.3f}" for x, y in pts)}" class="{cls}" '
                    f'clip-path="url(#{clip})"/>')

    def project(self, shape, clip=None, only=None):
        t = self.transformed(shape)
        groups = TechDraw.projectEx(t, V(0, 0, 1))
        for idx in (0, 3):
            g = groups[idx]
            if g and not g.isNull():
                edges = g.Edges if only is None else [e for e in g.Edges if only(e)]
                self.draw_edges(edges, clip=clip)

    def section(self, shape, w0, clip=None):
        """Section by the plane w = w0: keep material at w <= w0, hatch the cut faces, draw what lies beyond."""
        t = self.transformed(shape)
        bb = t.BoundBox
        half = Part.makeBox(bb.XLength + 20, bb.YLength + 20, w0 - bb.ZMin + 10,
                            V(bb.XMin - 10, bb.YMin - 10, bb.ZMin - 10))
        kept = t.common(half)
        cut_faces = [f for f in kept.Faces if abs(f.BoundBox.ZMin - w0) < 1e-6 and abs(f.BoundBox.ZMax - w0) < 1e-6]
        for f in cut_faces:
            d = ""
            for wire in f.Wires:
                pts = [self.pg_uv(p.x, p.y) for p in wire.discretize(Deflection=0.004)]
                d += "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in pts) + " Z "
            extra = f' clip-path="url(#{clip})"' if clip else ""
            self.sh.add(f'<path d="{d}" class="hatch" fill-rule="evenodd"{extra}/>')
        groups = TechDraw.projectEx(kept, V(0, 0, 1))
        for idx in (0, 3):
            g = groups[idx]
            if g and not g.isNull():
                self.draw_edges(g.Edges, clip=clip)

    # ---- annotation in model coordinates
    def centre_line(self, p, q, ext=3.0):
        a, b = self.pg(p), self.pg(q)
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        self.sh.line((a[0] - dx * ext, a[1] - dy * ext), (b[0] + dx * ext, b[1] + dy * ext), "centre")

    def centre_mark(self, p, r_model, ext=2.0):
        c = self.pg(p)
        r = r_model * self.k + ext
        self.sh.line((c[0] - r, c[1]), (c[0] + r, c[1]), "centre")
        self.sh.line((c[0], c[1] - r), (c[0], c[1] + r), "centre")

    def circle(self, p, r_model, cls="centre"):
        c = self.pg(p)
        self.sh.add(f'<circle cx="{c[0]:.3f}" cy="{c[1]:.3f}" r="{r_model * self.k:.3f}" class="{cls}"/>')

    def dim(self, p, q, at, label, axis="h", inside=True, text_at=None):
        """Linear dimension between model points p and q along page x ('h') or page y ('v').

        at: page coordinate of the dimension line (y for 'h', x for 'v'); text_at: optional text position along it."""
        a, b = self.pg(p), self.pg(q)
        sh = self.sh
        if axis == "h":
            y = at
            for pt in (a, b):
                s = 1 if y > pt[1] else -1
                if abs(y - pt[1]) > 1.2:
                    sh.line((pt[0], pt[1] + s * 1.0), (pt[0], y + s * 1.5))
            x1, x2 = sorted((a[0], b[0]))
            sh.line((x1, y), (x2, y))
            if inside and x2 - x1 > 8:
                sh.arrow((x1, y), (-1, 0))
                sh.arrow((x2, y), (1, 0))
            else:
                sh.arrow((x1, y), (1, 0))
                sh.arrow((x2, y), (-1, 0))
                sh.line((x1 - 6, y), (x1, y))
                sh.line((x2, y), (x2 + 6, y))
            sh.text(text_at if text_at is not None else (x1 + x2) / 2, y - 1.0, label)
        else:
            x = at
            for pt in (a, b):
                s = 1 if x > pt[0] else -1
                if abs(x - pt[0]) > 1.2:
                    sh.line((pt[0] + s * 1.0, pt[1]), (x + s * 1.5, pt[1]))
            y1, y2 = sorted((a[1], b[1]))
            sh.line((x, y1), (x, y2))
            if inside and y2 - y1 > 8:
                sh.arrow((x, y1), (0, -1))
                sh.arrow((x, y2), (0, 1))
            else:
                sh.arrow((x, y1), (0, 1))
                sh.arrow((x, y2), (0, -1))
                sh.line((x, y1 - 6), (x, y1))
                sh.line((x, y2), (x, y2 + 6))
            sh.text(x - 1.0, text_at if text_at is not None else (y1 + y2) / 2, label, rotate=-90)

    def datum(self, p, letter, dx, dy):
        """Datum feature symbol: filled triangle on the model point p, leader to a boxed letter at page offset."""
        a = self.pg(p)
        sh = self.sh
        tri = 1.8 if dy > 0 else -1.8
        sh.add(f'<polygon points="{a[0] - 1.8:.3f},{a[1]:.3f} {a[0] + 1.8:.3f},{a[1]:.3f} {a[0]:.3f},{a[1] + tri * 1.6:.3f}"'
               ' class="arrow"/>')
        b = (a[0] + dx, a[1] + dy)
        sh.line(a, b)
        box_y = b[1] if dy > 0 else b[1] - 7
        sh.add(f'<rect x="{b[0] - 3.5:.3f}" y="{box_y:.3f}" width="7" height="7" class="thin"/>')
        sh.text(b[0], box_y + 5.3, letter, weight="bold")

    def leader(self, p, dx, dy, label, lines=None, anchor=None, arrow=True):
        """Leader from model point p to page offset (dx, dy), then a short shoulder and the label."""
        a = self.pg(p)
        b = (a[0] + dx, a[1] + dy)
        s = 1 if dx >= 0 else -1
        c = (b[0] + s * 4, b[1])
        if arrow:
            self.sh.arrow(a, (a[0] - b[0], a[1] - b[1]))
        self.sh.line(a, b)
        self.sh.line(b, c)
        anchor = anchor or ("start" if s > 0 else "end")
        tx = c[0] + s * 1
        for i, text in enumerate([label] + (lines or [])):
            self.sh.text(tx, c[1] + 1.2 + i * (TXT + 1.3), text, anchor=anchor)


def table(sh, x, y, title, header, rows, widths, row_h=7.0):
    sh.text(x, y - 3, title, anchor="start", weight="bold")
    total = sum(widths)
    allrows = [header] + rows
    for i, row in enumerate(allrows):
        top = y + i * row_h
        sh.line((x, top), (x + total, top), "thin" if i else "frame")
        cx = x
        for w, cell in zip(widths, row):
            sh.text(cx + 1.5, top + row_h - 2.0, cell, anchor="start", weight="bold" if i == 0 else "normal")
            cx += w
    bottom = y + len(allrows) * row_h
    sh.line((x, bottom), (x + total, bottom), "frame")
    cx = x
    for w in [0] + widths:
        cx += w
        sh.line((cx, y), (cx, bottom), "thin")
    return bottom


def frame(sh, title_lines):
    sh.add(f'<rect x="10" y="10" width="{W_PAGE - 20}" height="{H_PAGE - 20}" class="frame"/>')
    x0, y0, w, h = W_PAGE - 10 - 190, H_PAGE - 10 - 34, 190, 34
    sh.add(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" class="frame"/>')
    sh.text(x0 + 3, y0 + 8, "ACTUATOR HOUSING, LEFT-HAND  AH-30-L  REV C", size=4.5, anchor="start", weight="bold")
    for i, t in enumerate(title_lines):
        sh.text(x0 + 3, y0 + 15 + i * 5.5, t, size=3.2, anchor="start")
    sh.text(x0 + w - 3, y0 + h - 3, f"SHEET {sh.number} OF {sh.total}", size=3.5, anchor="end", weight="bold")


def tap(h):
    return f"{h['thread']} × {fmt(h['depth'])} DEEP"


# ------------------------------------------------------------------------------------------------ geometry
cur = housing.build(S, "C")
old = housing.build(S, "B")
B = S["block"]
x0, x1, yb, zb = B["x0"], B["x1"], B["y"], B["z"]
zt = S["boss"]["z1"]
SC = 2.0

FRONT = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
TOP = ((1, 0, 0), (0, 0, -1), (0, 1, 0))
RIGHT = ((0, 0, -1), (0, 1, 0), (1, 0, 0))
BACK = ((-1, 0, 0), (0, 1, 0), (0, 0, -1))
SECT = ((1, 0, 0), (0, 0, 1), (0, -1, 0))
(fx, fz), (nx, nz), (dx, dz) = housing.incline_frame(S)
AUX = ((0, 1, 0), (-dx, 0, -dz), (nx, 0, nz))

sheets = [Sheet(i + 1, 3) for i in range(3)]
s1, s2, s3 = sheets

mid = housing.mid
sheets = [Sheet(i + 1, 3) for i in range(3)]
s1, s2, s3 = sheets

# ------------------------------------------------------------------------------------------------ sheet 1
front = View(s1, FRONT, SC, (60 - SC * x0, 286))
top = View(s1, TOP, SC, (60 - SC * x0, 96))
side = View(s1, RIGHT, SC, (330 + SC * zt, 286))
front.project(old)
top.project(cur)
side.project(cur)
s1.text(170, 404, "FRONT VIEW", size=4.5, weight="bold")
s1.text(170, 34, "TOP VIEW", size=4.5, weight="bold")
s1.text(368, 404, "RIGHT SIDE VIEW", size=4.5, weight="bold")

front.centre_line((x0 - 2, 0, zb), (x1 + 2, 0, zb))
front.centre_line((0, -yb - 2, zb), (0, yb + 2, zb))
front.circle((0, 0, zt), S["boss_holes"]["pcd"] / 2)
front.dim((x0, -yb, zb), (x1, -yb, zb), 392, fmt(x1 - x0))
front.dim((x0, -yb, zb), (0, -yb, zb), 380, fmt(-x0))
front.dim((x0, yb, zb), (x0, -yb, zb), 44, fmt(2 * yb), axis="v")
kw = S["keyway"]
front.centre_line((kw["x"], -yb, zb), (kw["x"], -yb + kw["depth"] + 2, zb), ext=1.5)
front.dim((0, -yb, zb), (kw["x"], -yb, zb), 368, fmt(kw["x"]))
front.dim((kw["x"] - kw["w"] / 2, -yb + kw["depth"], zb), (kw["x"] + kw["w"] / 2, -yb + kw["depth"], zb), 380, fmt(kw["w"]))
front.dim((kw["x"] + kw["w"] / 2, -yb + kw["depth"], zb), (kw["x"] + kw["w"] / 2, -yb, zb), 182, fmt(kw["depth"]),
          axis="v", inside=False)
front.leader((kw["x"] + 1, -yb + kw["depth"], zb), 26, 14, "KEYWAY, THRU FULL LENGTH IN Z")
ob = S["boss_holes_rev_b"]
r = S["boss_holes"]["pcd"] / 2
front.leader((r + TAP["M3"] / 2 * 0.7, TAP["M3"] / 2 * 0.7, zt), 24, -98,
             f"{ob['n']}× {tap(S['boss_holes'])} EQ SP", [f"ON PCD {fmt(S['boss_holes']['pcd'])}, FIRST HOLE ON +X AXIS"])
fp = S["front_pockets"]
yi, yo = fp["rib"] / 2, fp["rib"] / 2 + fp["ly"]
xp1 = fp["x0"] + fp["lx"]
front.dim((0, yb, zb), (fp["x0"], yo, zb), 206, fmt(fp["x0"]))
front.dim((fp["x0"], yo, zb), (xp1, yo, zb), 206, fmt(fp["lx"]))
front.dim((xp1, yo, zb), (xp1, yi, zb), 294, fmt(fp["ly"]), axis="v")
front.dim((xp1, yi, zb), (xp1, -yi, zb), 294, fmt(fp["rib"]), axis="v", inside=False)
front.leader((fp["x0"] + 4, -yi - fp["ly"] * 0.6, zb - fp["depth"]), 70, 60,
             f"2× POCKET {fmt(fp['lx'])} × {fmt(fp['ly'])} × {fmt(fp['depth'])} DEEP", ["RIB CENTRED ON X AXIS"])
for tag, (hx, hy) in S["mount"]["at"].items():
    front.centre_mark((hx, hy, zb), S["mount"]["d"] / 2)
    a = front.pg((hx, hy, zb))
    s1.text(a[0] + (-8 if hx < 0 else 9), a[1] + (-5 if hy > 0 else 9), tag, weight="bold")
m = S["mount"]
front.leader((-30 + 2.75 * 0.7, 26 + 2.75 * 0.7, zb), 12, -36, f"4× Ø{fmt(m['d'])} THRU, SEE HOLE TABLE")
s1.text(268, 200, "INCLINED FACE: SEE VIEW E, SHEET 3", size=3.2, anchor="start")

top.centre_line((0, yb, -2), (0, yb, zt + 2))
xs = housing.top_hole_xs(S)
th = S["top_holes"]
for x in xs:
    top.centre_mark((x, yb, th["z"]), TAP["M3"] / 2)
top.dim((x0, yb, 0), (xs[0], yb, th["z"]), 82, fmt(th["first_from_left"]))
top.dim((xs[0], yb, th["z"]), (xs[1], yb, th["z"]), 82, fmt(th["chain"]))
top.dim((xs[2], yb, th["z"]), (x1, yb, 0), 82, fmt(th["third_from_right"]))
top.dim((x0, yb, 0), (x0, yb, th["z"]), 50, fmt(th["z"]), axis="v")
top.dim((x0, yb, 0), (x0, yb, zb), 40, fmt(zb), axis="v")
top.dim((x0, yb, 0), (-S["boss"]["d"] / 2, yb, zt), 30, fmt(zt), axis="v")
top.leader((xs[1] + TAP["M3"] / 2 * 0.7, yb, th["z"] + TAP["M3"] / 2 * 0.7), 16, 14, f"3× {tap(th)}")
zlow = zb - (x1 - fx) * math.tan(math.radians(S["incline"]["angle"]))
top.dim((fx, yb, zb), (x1, yb, zlow), 162, fmt(x1 - fx))
a, b = top.pg((fx, yb, zb)), top.pg((x1, yb, zlow))
s1.line((a[0] + 1, a[1]), (a[0] + 34, a[1]), "thin")
ang = math.radians(S["incline"]["angle"])
R = 22
e2 = (a[0] + R * math.cos(ang), a[1] - R * math.sin(ang))
s1.add(f'<path d="M {a[0] + R:.3f},{a[1]:.3f} A {R} {R} 0 0 0 {e2[0]:.3f},{e2[1]:.3f}" class="thin"/>')
s1.arrow((a[0] + R, a[1]), (0, 1))
s1.arrow(e2, (-math.sin(ang), -math.cos(ang)))
s1.text(a[0] + R + 12, a[1] - 3, f"{fmt(S['incline']['angle'])}°")
mid_s = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
nrm = (math.sin(ang), math.cos(ang))
start = (mid_s[0] + nrm[0] * 28, mid_s[1] - nrm[1] * 28)
tip = (mid_s[0] + nrm[0] * 5, mid_s[1] - nrm[1] * 5)
s1.line(start, tip, "vis")
s1.arrow(tip, (tip[0] - start[0], tip[1] - start[1]), 4, 1.6)
s1.text(start[0] + 4, start[1] - 2, "E", size=5, weight="bold")

sp = S["side_port"]
side.centre_line((x1, -yb, sp["z"]), (x1, yb + 4, sp["z"]))
side.centre_line((x1, 0, -2), (x1, 0, zt + 2))
side.dim((x1, yb, 0), (x1, yb, sp["z"]), 200, fmt(sp["z"]), inside=False)
side.leader((x1, sp["d"] / 2 * 0.7, sp["z"] - sp["d"] / 2 * 0.7), 22, -40, f"Ø{fmt(sp['d'])} THRU INTO POCKET, ON X AXIS")

notes = [
    "NOTES",
    "1. DIMENSIONS IN MM. GENERAL TOLERANCE ±0.1 UNLESS STATED.",
    "   THIRD ANGLE PROJECTION. HIDDEN LINES NOT SHOWN.",
    "2. DATUM A: BACK (MOUNTING) FACE. DATUM B: AXIS OF THE",
    f"   Ø{fmt(S['bore']['d'])} BORE. ORIGIN ON B IN THE PLANE OF A. X ALONG THE",
    "   LENGTH (TO THE RIGHT IN THE FRONT VIEW), Y UP IN THE FRONT",
    "   VIEW, Z FROM A TOWARDS THE OUTPUT (FRONT) FACE.",
    "3. RADII DRAWN BUT NOT DIMENSIONED: OUTSIDE CORNERS OF THE",
    f"   BLOCK R{fmt(B['corner_r'])}; INSIDE CORNERS OF POCKETS R{fmt(S['pocket_r'])}. ALL OTHER",
    "   EDGES SHARP; DO NOT MODEL EDGE BREAKS.",
    "4. TOLERANCED SIZES (FIT SYMBOLS): MODEL AT THE MIDDLE OF",
    "   THE TOLERANCE ZONE. LIMITS: TABLE 2, SHEET 3.",
    "5. TAPPED HOLES: MODEL AS PLAIN FLAT-BOTTOMED HOLES AT THE",
    "   TAP DRILL DIAMETER (TABLE 3, SHEET 3), AS DEEP AS THE",
    "   THREAD. EVERY HOLE DEPTH IS MEASURED ALONG THE HOLE AXIS",
    "   FROM THE FACE THE HOLE STARTS IN.",
    "6. THIS SET SHOWS THE LEFT-HAND HOUSING AH-30-L. THE RIGHT-",
    "   HAND HOUSING AH-30-R IS ITS MIRROR IMAGE IN THE PLANE X = 0",
    "   (THE YZ PLANE THROUGH DATUM B), IN THE SAME FRAME.",
    f"7. REV C (ECN-31): THE BOSS HOLES ARE NOW {S['boss_holes']['n']}× {S['boss_holes']['thread']} ×",
    f"   {fmt(S['boss_holes']['depth'])} DEEP, EQUALLY SPACED ON PCD {fmt(S['boss_holes']['pcd'])}, THE FIRST AT "
    f"{fmt(S['boss_holes']['start'])}°",
    "   FROM +X. THE FRONT VIEW IS NOT REDRAWN AND STILL SHOWS",
    "   THE REV B HOLES. ALL OTHER VIEWS AND TABLES ARE CURRENT.",
    "8. HOLES TAGGED M1-M4, D1, D2: POSITIONS IN THE HOLE TABLE",
    "   (SHEET 3), COORDINATES FROM THE ORIGIN.",
]
for i, t in enumerate(notes):
    s1.text(432, 28 + i * 6.2, t, size=3.4 if i else 4.2, anchor="start", weight="bold" if i == 0 else "normal")
frame(s1, ["MATERIAL: AL 6082-T6, MACHINED.  SCALE 2:1 (DO NOT SCALE)",
           "SHEET 1: FRONT, TOP AND RIGHT SIDE VIEWS, NOTES",
           "SYNTHETIC PART DRAWN FOR THIS SAMPLE TASK"])

# ------------------------------------------------------------------------------------------------ sheet 2
back = View(s2, BACK, SC, (60 + SC * x1, 132))
sect = View(s2, SECT, SC, (60 - SC * x0, 360))
back.project(cur)
sect.section(cur, 0.0)
s2.text(170, 246, "BACK VIEW", size=4.5, weight="bold")
s2.text(170, 404, "SECTION A-A", size=4.5, weight="bold")
back.centre_line((x0 - 2, 0, 0), (x1 + 2, 0, 0))
back.centre_line((0, -yb - 2, 0), (0, yb + 2, 0))
bh = S["back_holes"]
back.circle((0, 0, 0), bh["pcd"] / 2)
a45 = math.radians(bh["start"])
rb = bh["pcd"] / 2
back.leader((-rb * math.cos(a45) - 0.9, rb * math.sin(a45) + 0.9, 0), 40, -62,
            f"{bh['n']}× {tap(bh)} EQ SP", [f"ON PCD {fmt(bh['pcd'])}"])
c = back.pg((0, 0, 0))
h1 = back.pg((rb * math.cos(a45), rb * math.sin(a45), 0))
R = 40
ang = math.atan2(-(h1[1] - c[1]), h1[0] - c[0])
s2.add(f'<path d="M {c[0] - R:.3f},{c[1]:.3f} A {R} {R} 0 0 1 {c[0] + R * math.cos(ang):.3f},{c[1] - R * math.sin(ang):.3f}" class="thin"/>')
s2.line(c, (c[0] + (R + 4) * math.cos(ang), c[1] - (R + 4) * math.sin(ang)), "thin")
s2.arrow((c[0] - R, c[1]), (0, 1))
s2.arrow((c[0] + R * math.cos(ang), c[1] - R * math.sin(ang)), (math.sin(ang), math.cos(ang)))
s2.text(c[0] - R * 0.93, c[1] - R * 0.42, f"{fmt(bh['start'])}°")
pl = S["pilot"]
back.leader((pl["d"] / 2 * math.cos(math.radians(200)), pl["d"] / 2 * math.sin(math.radians(200)), 0), 70, 24,
            f"Ø{fmt(pl['d'])} {pl['fit']} × {fmt(pl['depth'])} DEEP")
for tag, (hx, hy) in S["mount"]["at"].items():
    back.centre_mark((hx, hy, 0), S["mount"]["cb_d"] / 2)
    a = back.pg((hx, hy, 0))
    s2.text(a[0] + (13 if hx < 0 else -13), a[1] + (-8 if hy > 0 else 12), tag, weight="bold")
back.leader((-30 - m["cb_d"] / 2 * 0.7, -26 - m["cb_d"] / 2 * 0.7, 0), 20, 44,
            f"4× Ø{fmt(m['d'])} THRU, C'BORE Ø{fmt(m['cb_d'])} × {fmt(m['cb_depth'])} DEEP")
dw = S["dowel"]
for tag, (hx, hy) in dw["at"].items():
    back.centre_mark((hx, hy, 0), dw["d"] / 2)
    a = back.pg((hx, hy, 0))
    s2.text(a[0] + 8, a[1] - 4, tag, weight="bold")
back.leader((-30 - dw["d"] / 2 * 0.7, -dw["d"] / 2 * 0.7, 0), 34, 12,
            f"2× Ø{fmt(dw['d'])} {dw['fit']} × {fmt(dw['depth'])} DEEP (DOWEL HOLES)")
bp = S["back_pocket"]
isl = S["island"]
back.centre_line((bp["cx"], -bp["ly"] / 2 - 3, 0), (bp["cx"], yb + 6, 0))
back.dim((0, yb, 0), (bp["cx"], yb, 0), 44, fmt(bp["cx"]))
back.dim((bp["cx"] - bp["lx"] / 2, -bp["ly"] / 2, 0), (bp["cx"] + bp["lx"] / 2, -bp["ly"] / 2, 0), 216, fmt(bp["lx"]))
back.dim((bp["cx"] + bp["lx"] / 2, bp["ly"] / 2, 0), (bp["cx"] + bp["lx"] / 2, -bp["ly"] / 2, 0), 40, fmt(bp["ly"]), axis="v")
back.leader((bp["cx"] + bp["lx"] / 2 - 0.5, bp["ly"] / 2 - 0.5, 0), 4, -46,
            f"POCKET {fmt(bp['lx'])} × {fmt(bp['ly'])} × {fmt(bp['depth'])} DEEP, CENTRED ON X AXIS", anchor="start")
back.leader((bp["cx"] - isl["d"] / 2 * 0.7, -isl["d"] / 2 * 0.7, 0), 10, 92,
            f"Ø{fmt(isl['d'])} ISLAND, FACE {fmt(isl['below_a'])} BELOW A, SEE DETAIL Y", anchor="start")
pa, pb = back.pg((x1 + 4, 0, 0)), back.pg((x0 - 4, 0, 0))
s2.line((pa[0] - 8, pa[1]), (pa[0], pa[1]), "vis")
s2.line((pb[0], pb[1]), (pb[0] + 8, pb[1]), "vis")
for q in (pa, pb):
    s2.line((q[0], q[1]), (q[0], q[1] - 9), "vis")
    s2.arrow((q[0], q[1] - 10), (0, -1), 3.5, 1.4)
    s2.text(q[0], q[1] - 15, "A", size=5, weight="bold")

sect.centre_line((0, 0, -2), (0, 0, zt + 2))
bd = S["bore"]["d"]
sect.dim((x0, 0, 0), (x0, 0, zb), 48, fmt(zb), axis="v")
sect.dim((x0, 0, 0), (-S["boss"]["d"] / 2, 0, zt), 34, fmt(zt), axis="v")
sect.dim((-bd / 2, 0, zt), (-bd / 2, 0, S["bore"]["floor_z"]), 103, fmt(zt - S["bore"]["floor_z"]), axis="v")
sect.dim((-bd / 2, 0, zt), (bd / 2, 0, zt), 272, f"Ø{fmt(bd)} {S['bore']['fit']}")
sect.dim((-S["boss"]["d"] / 2, 0, zt), (S["boss"]["d"] / 2, 0, zt), 260, f"Ø{fmt(S['boss']['d'])}")
sect.dim((-S["thru"]["d"] / 2, 0, 12), (S["thru"]["d"] / 2, 0, 12), sect.pg((0, 0, 12))[1], f"Ø{fmt(S['thru']['d'])}")
sect.dim((-pl["d"] / 2, 0, 0), (pl["d"] / 2, 0, 0), 372, f"Ø{fmt(pl['d'])} {pl['fit']}")
sect.dim((pl["d"] / 2, 0, 0), (pl["d"] / 2, 0, pl["depth"]), 190, fmt(pl["depth"]), axis="v", inside=False)
sect.datum((-36, 0, 0), "A", 0, 10)
zc = (bd / 2 + 0.6, 0, zt - 2.4)
sect.circle(zc, 4.0, "thin")
q = sect.pg(zc)
s2.text(q[0] + 11, q[1] - 7, "Z", size=5, weight="bold")
yc = (bp["cx"], 0, 4.0)
sect.circle(yc, 12.0, "thin")
q = sect.pg(yc)
s2.text(q[0] + 30, q[1] - 22, "Y", size=5, weight="bold")

# detail Z (6:1) and detail Y (3:1), clipped to circles
DZ, cz = 6.0, (330.0, 292.0)
s2.defs.append(f'<clipPath id="cz"><circle cx="{cz[0]}" cy="{cz[1]}" r="{DZ * 4.0}"/></clipPath>')
detail = View(s2, SECT, DZ, (cz[0] - DZ * zc[0], cz[1] + DZ * zc[2]))
detail.section(cur, 0.0, clip="cz")
s2.add(f'<circle cx="{cz[0]}" cy="{cz[1]}" r="{DZ * 4.0}" class="thin"/>')
s2.text(cz[0], cz[1] + DZ * 4.0 + 12, "DETAIL Z  SCALE 6:1", size=4.5, weight="bold")
g = S["groove"]
zg1, zg0 = zt - g["from_front"], zt - g["from_front"] - g["w"]
xin = bd / 2 - 1.6
detail.dim((bd / 2, 0, zt), (bd / 2, 0, zg1), detail.pg((xin, 0, 0))[0], fmt(g["from_front"]), axis="v", inside=False)
detail.dim((g["d"] / 2, 0, zg1), (g["d"] / 2, 0, zg0), detail.pg((xin, 0, 0))[0], fmt(g["w"]), axis="v", inside=False)
detail.leader((g["d"] / 2, 0, zg0 + 0.3), 26, 22, f"GROOVE Ø{fmt(g['d'])}")
ch = S["bore"]["chamfer"]
detail.leader((bd / 2 + ch / 2, 0, zt - ch / 2), -18, -22, f"{fmt(ch)} × 45°")

DY, cy = 3.0, (480.0, 290.0)
s2.defs.append(f'<clipPath id="cy"><circle cx="{cy[0]}" cy="{cy[1]}" r="{DY * 12.0}"/></clipPath>')
dety = View(s2, SECT, DY, (cy[0] - DY * yc[0], cy[1] + DY * yc[2]))
dety.section(cur, 0.0, clip="cy")
s2.add(f'<circle cx="{cy[0]}" cy="{cy[1]}" r="{DY * 12.0}" class="thin"/>')
s2.text(cy[0], cy[1] + DY * 12.0 + 12, "DETAIL Y  SCALE 3:1", size=4.5, weight="bold")
xl = bp["cx"] - bp["lx"] / 2
dety.dim((xl, 0, 0), (xl, 0, bp["depth"]), dety.pg((xl + 2.2, 0, 0))[0], fmt(bp["depth"]), axis="v")
dety.dim((bp["cx"] - isl["d"] / 2, 0, isl["below_a"]), (bp["cx"] - isl["d"] / 2, 0, 0),
         dety.pg((xl + 3.6, 0, 0))[0], fmt(isl["below_a"]), axis="v", inside=False)
dety.dim((bp["cx"] - isl["d"] / 2, 0, 0), (bp["cx"] + isl["d"] / 2, 0, 0), dety.pg((0, 0, -3.0))[1], f"Ø{fmt(isl['d'])}")
hx = bp["cx"] + TAP[isl["thread"]] / 2
dety.dim((hx, 0, isl["below_a"]), (hx, 0, isl["below_a"] + isl["depth"]), dety.pg((hx + 2.4, 0, 0))[0],
         fmt(isl["depth"]), axis="v", inside=False)
dety.leader((bp["cx"] - TAP["M3"] / 2, 0, isl["below_a"] + isl["depth"] - 1), -10, -34,
            f"{isl['thread']} × {fmt(isl['depth'])} DEEP", anchor="end")
frame(s2, ["MATERIAL: AL 6082-T6, MACHINED.  SCALE 2:1 UNLESS STATED",
           "SHEET 2: BACK VIEW, SECTION A-A, DETAILS Y AND Z",
           "SYNTHETIC PART DRAWN FOR THIS SAMPLE TASK"])

# ------------------------------------------------------------------------------------------------ sheet 3
rows = []
for tag, (hx, hy) in S["mount"]["at"].items():
    rows.append([tag, fmt(hx), fmt(hy), f"Ø{fmt(m['d'])} THRU, C'BORE Ø{fmt(m['cb_d'])} × {fmt(m['cb_depth'])} DEEP FROM A"])
for tag, (hx, hy) in dw["at"].items():
    rows.append([tag, fmt(hx), fmt(hy), f"Ø{fmt(dw['d'])} {dw['fit']} × {fmt(dw['depth'])} DEEP FROM A"])
y = table(s3, 30, 40, "HOLE TABLE (AH-30-L AS DRAWN; COORDINATES FROM THE ORIGIN, NOTE 2)",
          ["TAG", "X", "Y", "HOLE"], rows, [18, 22, 22, 120])
lim = []
for key, name in (("bore", "BEARING BORE"), ("pilot", "MOTOR PILOT"), ("dowel", "DOWEL HOLES")):
    f = S[key]
    lim.append([f"Ø{fmt(f['d'])} {f['fit']}", name, f"{f['dev'][1]:+.3f}", f"{f['dev'][0]:+.3f}" if f['dev'][0] else "0"])
y = table(s3, 30, y + 22, "TABLE 2 - LIMITS OF TOLERANCED SIZES (NOTE 4)",
          ["SIZE", "FEATURE", "UPPER DEVIATION", "LOWER DEVIATION"], lim, [30, 50, 42, 42])
taps = [[k, fmt(v)] for k, v in TAP.items()]
table(s3, 30, y + 22, "TABLE 3 - TAP DRILL DIAMETERS (NOTE 5)", ["THREAD", "TAP DRILL Ø"], taps, [30, 40])
revs = [["A", "FIRST ISSUE"],
        ["B", "MOTOR PILOT DEEPENED"],
        ["C", "ECN-31: BOSS HOLES, SEE NOTE 7 (FRONT VIEW NOT REDRAWN)"]]
table(s3, 300, 40, "REVISIONS", ["REV", "DESCRIPTION"], revs, [16, 150])

KA = 3.0
v_f = -dx * fx - dz * fz
aux = View(s3, AUX, KA, (380.0, 250.0 + KA * v_f))
pf = fx * nx + fz * nz
t = aux.transformed(cur)
on_face = [e for e in t.Edges if abs(e.BoundBox.ZMax - pf) < 1e-6 and abs(e.BoundBox.ZMin - pf) < 1e-6]
aux.draw_edges(on_face)
s3.text(380, 318, "VIEW E  SCALE 3:1  (TRUE SHAPE OF THE INCLINED FACE ONLY)", size=4.5, weight="bold")
aux.centre_line((fx, -yb, fz), (fx, yb, fz), ext=8)
aux.centre_line((fx + 4 * dx, 0, fz + 4 * dz), (fx - 13 * dx, 0, fz - 13 * dz))
shp = S["sensor_holes"]
pts = housing.sensor_points(S)
for p_ in pts:
    aux.centre_mark(p_, TAP["M4"] / 2)
aux.dim(pts[1], pts[0], 236, fmt(2 * shp["y"]))
aux.dim((fx, pts[0][1], fz), pts[0], aux.pg(pts[0])[0] + 22, fmt(shp["from_fold"]), axis="v", inside=False)
s3.text(aux.pg((fx, -yb, fz))[0] - 10, aux.pg((fx, -yb, fz))[1] + 1.2, "FOLD LINE (EDGE WITH THE FRONT FACE)", size=3.2, anchor="end")
for tag, (hx, hy) in S["mount"]["at"].items():
    if hx > 50:
        hz = fz + (hx - fx) * (dz / dx)
        a = aux.pg((hx, hy, hz))
        s3.text(a[0] + (12 if hy > 0 else -12), a[1] + 12, tag, weight="bold")
aux.leader((pts[1][0], pts[1][1] - TAP["M4"] / 2 * 0.7, pts[1][2]), -46, -34,
           f"2× {tap(shp)}", ["AXES NORMAL TO THE INCLINED FACE", "SYMMETRIC ABOUT THE X AXIS"], anchor="end")
frame(s3, ["MATERIAL: AL 6082-T6, MACHINED.",
           "SHEET 3: HOLE TABLE, LIMITS, TAP DRILLS, REVISIONS, VIEW E",
           "SYNTHETIC PART DRAWN FOR THIS SAMPLE TASK"])

for sh in sheets:
    with open(os.path.join(HERE, f"AH-30-L_sheet{sh.number}.svg"), "w") as fh:
        fh.write(sh.svg())
print("drew", len(sheets), "sheets")
