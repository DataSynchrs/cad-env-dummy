"""Build board-netlist's inputs, answer key and reference solution from the board's KiCad layout (task author only).

    docker build -t board-tools source/
    docker run --rm -v "$PWD":/t -w /t board-tools python3 source/prepare.py

Reads source/ecat-extension/EcatExBrd.kicad_pcb.xz (a six-layer, two-sided EtherCAT and encoder-interface extension
board of an open motor-driver design, BSD-3-Clause; commit in THIRD_PARTY.md) with KiCad's own Python module, and
writes:

  environment/views/top.png, inner1-4.png, bottom.png   the six copper layers as the agent sees them
  environment/board-notes.md             views, marks, frame, parts list (designator, value, package), pin numbering
  tests/verifier/reference.json          identifiable pins and their nets, the graded groups, pin-name aliases
  solution/answer.json                   the full netlist read from the layout
  solution/visible-groups.json           the graded groups alone, for an alternative case
  solution/traps.json                    pins for the wrong-answer cases (a via followed to the wrong layer, ...)
  source/visibility-report.json          what is visible and graded, and the results of the proofs below

The views are rendered, not plotted: the outer layers show solder mask over copper (copper under the mask is only a
lighter tone of green, with a raised edge), exposed pads, drill holes, part bodies, white silkscreen marks and
designators, with blur, uneven light and sensor noise; the inner layers show bare copper on laminate. No colour
in them is exact, so copper has to be read by tone and shape, as on a photograph.

How the views and the grading stay consistent: both are made from the same geometry here.

1. Each outer view draws the board's copper for its side, then every part body on that side as an opaque shape
   (the footprint's fabrication outline; the courtyard when there is none; none for a part the layout marks as not
   fitted, which the notes list as such), a pin-1 mark (a white dot, or a white
   bar on a diode) on every part whose pins are numbered from a mark, and the designators, each placed clear of
   tracks, pads and vias where there is room. Inner views draw only copper and holes.
2. Everything drawn over the copper hides it. Each copper shape is cut by what covers it; what is left (slivers
   under two pixels wide removed) is the shown copper. Two pieces of shown copper of one net on one layer join where
   they overlap; a via (all vias and plated holes go through all six layers) joins the layers on which its hole
   shows and it has copper; a pin joins all its own pads. A group of pins is graded only when shown copper joins it.
3. A pin is graded only when it can be identified: some pad of it shows (a quarter of the pad or more, and at least 0.02 mm2), its part's
   designator is drawn, its number follows from the marks and the numbering rules in the notes (checked here
   against the footprint's real numbers for every part; parts whose numbers do not follow are left ungraded), it is
   not a pad under the middle of a chip, and its pad is not merged in the image with a pad of another pin.
4. Pixel proof on the final, noisy images: a fixed reader (a 3x3 median filter, then each pixel to the nearest
   colour of the rendering palette) labels copper. No connected patch of read copper may hold copper of two nets,
   every graded group must be joined in the read pixels too (patches joined only through shown vias and pins; a
   group the pixels do not join is split), and every graded pin must read as pad.
5. Tracing by eye (EYE_TRACE below): fifteen graded groups of the hardest kinds were followed by the author in the
   final images; the groups the author could not follow (NOT_FOLLOWED_BY_EYE) are not graded.
Any failure of a rule the views depend on stops the script.
"""

import json
import lzma
import math
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pcbnew
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import nearest_points, polygonize, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

pcbnew.SwigPyIterator.next = pcbnew.SwigPyIterator.__next__   # SWIG iterators under Python 3.14

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
PCB_XZ = HERE / "ecat-extension" / "EcatExBrd.kicad_pcb.xz"
SCALE = 50.0            # px per mm: 0.4 mm-pitch pads (0.2 mm wide, 0.2 mm apart) are 10 px wide and 10 px apart,
                        # and the closest copper of two nets (0.15 mm) is 7 px apart
SS = 3                  # supersampling of the rendering
MARGIN = 3.0            # mm of page around the board
PX = 1.0 / SCALE
PAD_MIN_VISIBLE = 0.25  # a pad shows when at least this share of it is uncovered (a chip pad's toe beyond the body)
PAD_MIN_AREA = 0.02     # ... and at least this many mm2 of it (50 pixels)
MARK_R = 0.22           # pin-1 dot radius, mm
BAR_W = 0.18            # diode bar width, mm
FONT_MM = 0.75          # designator height, mm
VIEWS = [("top", pcbnew.F_Cu), ("inner1", pcbnew.In1_Cu), ("inner2", pcbnew.In2_Cu), ("inner3", pcbnew.In3_Cu),
         ("inner4", pcbnew.In4_Cu), ("bottom", pcbnew.B_Cu)]
INNER = ("inner1", "inner2", "inner3", "inner4")
LAYER = dict(VIEWS)
OUTER = ("top", "bottom")
SEED = 20261220
# Tracing by eye. Graded groups of the hardest kinds were followed by the task author in the final images (each pin
# found from the marks and the notes, the copper followed pad to pad, through each via, on every layer it uses). The
# ones followed are listed with their path; the ones the author could not follow with confidence are removed from
# grading (NOT_FOLLOWED_BY_EYE: one pin of each).
EYE_TRACE = [
    ("U10.17 - U9.3", "bottom 0.4 mm-pitch pin to a top chip: bottom track to a via, top track to U9 pin 3"),
    ("U10.18 - U9.1", "bottom 0.4 mm-pitch pin to a top chip: bottom track round the next via to its own via, top "
                      "track to U9 pin 1"),
    ("U14.17 - U13.3", "bottom 0.4 mm-pitch pin to a top chip through one via"),
    ("U14.19 - U13.4", "bottom 0.4 mm-pitch pin to a top chip through one via"),
    ("U10.4 - U14.4", "two bottom 0.4 mm-pitch chips: via, inner 2 bus across the board (track order kept through "
                      "both bends), via"),
    ("U10.22 - R41.2", "bottom 0.4 mm-pitch pin, via, inner 3 track up the left side and across, via, top track"),
    ("U14.22 - R49.2", "bottom 0.4 mm-pitch pin, via, inner 3 track down and across, via, top track"),
    ("U6.13 - R18.2", "bottom 0.5 mm-pitch chip, numbered as seen from below, short bottom track past a via"),
    ("C13.1 C14.1 C15.1 C16.1 FB2.2", "a small bottom pour, 0.15 mm from the ground pour around it"),
    ("C26.1 C27.1 C28.1 C29.1 FB3.2", "a small bottom pour, 0.15 mm from the ground pour around it"),
    ("C21.1 R26.1 J4.13", "a bottom shield pour beside another pour, a thin gap between them, thermal spokes"),
    ("C34.1 R36.1 J5.14", "a bottom shield pour beside another pour, a thin gap between them, thermal spokes"),
    ("D11.1 - J10.3", "top chip to a bottom connector's plated pin, counted from the bottom connector's dot"),
    ("R58.1 - J11.5", "top passive to a bottom connector's plated pin"),
    ("R38.2 - J6.4", "top passive to a bottom connector's plated pin"),
]
NOT_FOLLOWED_BY_EYE = {("U12", "28"),    # SCLK: the branch to U12 could not be told apart from a neighbouring line
                       ("U6", "32"),     # PHY reset: the inner 3 route from U6's via could not be followed
                       ("U6", "11"),     # MDIO data: route leaves the area on inner 2 and 3, not followed
                       ("U6", "12")}     # MDIO clock: same route
TITLES = {"top": "TOP - layer 1 of 6 - seen from above",
          "inner1": "INNER 1 - layer 2 of 6 - seen from above",
          "inner2": "INNER 2 - layer 3 of 6 - seen from above",
          "inner3": "INNER 3 - layer 4 of 6 - seen from above",
          "inner4": "INNER 4 - layer 5 of 6 - seen from above",
          "bottom": "BOTTOM - layer 6 of 6 - seen from below (mirrored left-right)"}

# Rendering palette (before blur, light and noise). Classes: 0 page, 1 board or laminate, 2 copper (under mask on
# the outer layers), 3 exposed pad, 4 hole, 5 body, 6 body line, 7 silkscreen.
PALETTE = {
    "outer": {0: (246, 246, 242), 1: (24, 74, 44), 2: (52, 116, 66), 3: (204, 168, 96), 4: (30, 28, 26),
              6: (112, 112, 114), 7: (232, 232, 222)},
    "inner": {0: (246, 246, 242), 1: (170, 146, 96), 2: (206, 126, 80), 4: (34, 30, 26)},
}
BODY_COLOURS = {"R": (34, 34, 36), "C": (158, 128, 92), "L": (70, 70, 72), "FB": (46, 46, 50), "D": (40, 40, 44),
                "LED": (176, 150, 116), "Q": (38, 38, 42), "U": (34, 34, 38), "Y": (176, 176, 180),
                "J": (66, 70, 74), "JP": (60, 60, 64), "SW": (196, 196, 190), "H": (120, 122, 128)}

# Numbering rule by footprint name (library prefix removed). The rules are written into the notes and checked below
# against each part's real pad numbers; a part whose numbers do not follow its rule is not graded.
def rule_of(name):
    if name.startswith(("R_", "C_", "L_", "SW_SPST")):
        return "either"
    if name.startswith(("LED_", "Diodes_DSN")):
        return "diode"
    if name.startswith(("Hirose_DF13", "SolderJumper-3", "Harwin_M50", "RJ45_")):
        return "row"
    if name.startswith("ADM6-"):
        return "grid"
    return "chip"


# The parts list the agent gets: value and package in plain words. ICs and other semiconductors are described by
# function, not part number, and no maker's name is used; passives by value.
SEMI = {
    "74LVC1G06": ("single inverter, open drain", "USON-6, 1 x 1.5 mm, 0.5 mm pitch"),
    "74LVC1G125": ("single bus buffer, 3-state", "USON-6, 1 x 1.5 mm, 0.5 mm pitch"),
    "74LVC2G06": ("dual inverter, open drain", "USON-6, 1 x 1.5 mm, 0.5 mm pitch"),
    "ADM6_ADF6": ("board-to-board connector, 4 x 10 contacts", "4 rows of 10, 0.635 x 0.9 mm grid, 2 guide holes"),
    "B3U-3100P": ("push button", "3 x 2.5 mm, 2 pads"),
    "CAT24C16": ("I2C EEPROM, 16 kbit", "DFN-8, 3 x 2 mm, 0.5 mm pitch, exposed pad"),
    "CDCLVC1106": ("1:6 clock buffer", "TSSOP-14, 0.65 mm pitch"),
    "Conn_01x03": ("wire-to-board header, 3 pins", "1 x 3, 1.25 mm pitch, vertical"),
    "Conn_01x04": ("wire-to-board header, 4 pins", "1 x 4, 1.25 mm pitch, vertical"),
    "Conn_01x06": ("wire-to-board header, 6 pins", "1 x 6, 1.25 mm pitch, vertical"),
    "DP83826I": ("Ethernet PHY, 10/100", "VQFN-32, 5 x 5 mm, 0.5 mm pitch, exposed pad"),
    "IP4283CZ10": ("4-line ESD protection array", "DFN2510-10, 1 x 2.5 mm, 0.5 mm pitch"),
    "Jumper_4": ("jumper header, 4 pins in a cross", "4 pins, 1.27 mm pitch, through-hole"),
    "LED_GREEN": ("green LED", "0402"),
    "LED_RED": ("red LED", "0402"),
    "MAX3107": ("SPI to UART bridge", "TQFN-24, 3.5 x 3.5 mm, 0.4 mm pitch, exposed pad"),
    "Molex_480749101": ("RJ45 jack with magnetics and LEDs", "RJ45, horizontal, through-hole and SMD"),
    "OPA388": ("operational amplifier", "SOT-23-5"),
    "PESD12VA-SF": ("ESD protection diode, 12 V", "DSN0603-2, 0.6 x 0.3 mm"),
    "PESD6V5C1USF": ("ESD protection diode, 6.5 V", "DSN0603-2, 0.6 x 0.3 mm"),
    "SolderJumper_3_Open": ("solder jumper, 3 pads, open", "3 pads in a row, 0.64 mm pitch"),
    "THVD2450": ("RS-485 transceiver", "TDFN-8, 3 x 3 mm, 0.65 mm pitch, exposed pad"),
    "iC-MB4": ("BiSS / SSI encoder interface master", "TQFN-28, 5 x 5 mm, 0.5 mm pitch, exposed pad"),
}
PASSIVE_PACKAGE = {"0201": "0201", "0402": "0402", "0603": "0603", "0805": "0805"}


NOT_FITTED = "not fitted (pads only)"

# Functional blocks for the score, from the design's own schematic hierarchy. Each footprint's path names the sheet
# its symbol is on (the path without its last element); the sheets carry these names in the schematic, which also
# prefix the nets labelled on them ("/ECAT_0 - PHY/RBias"). The root sheet has nets like "/Analog_lim".
SHEETS = {"": "Main sheet",
          "/00000000-0000-0000-0000-00005fca1302": "ECAT_Extension",
          "/00000000-0000-0000-0000-00005fd43722": "ECAT_0 - PHY",
          "/00000000-0000-0000-0000-000060388925": "ECAT_1 - PHY",
          "/00000000-0000-0000-0000-00005ffc5cb5": "Sensor Channel #1",
          "/00000000-0000-0000-0000-000060a11b09": "Sensor Channel #2"}
BLOCK_CAP = 0.20        # no block weighs more than this share of the score


def block_weights(sizes):
    """Weight of each block: the square root of its graded pin count, capped at BLOCK_CAP of the total (the excess
    spread over the other blocks in proportion, repeated until no block is over the cap)."""
    w = {b: math.sqrt(n) for b, n in sizes.items()}
    capped = set()
    while True:
        free_total = sum(v for b, v in w.items() if b not in capped)
        room = 1.0 - BLOCK_CAP * len(capped)
        share = {b: (BLOCK_CAP if b in capped else w[b] / free_total * room) for b in w}
        over = {b for b in w if b not in capped and share[b] > BLOCK_CAP + 1e-12}
        if not over:
            return {b: round(v, 6) for b, v in share.items()}
        capped |= over


def bom_entry(value, name, fitted):
    """(value, package) for the parts list. Whether a part is fitted comes from the layout's own attributes (see
    `fitted` in main), never from its value: "TBD" only means the value is not stated."""
    entry = None
    if value in SEMI:
        entry = SEMI[value]
    else:
        kind = name.split("_")[0]
        pkg = next((v for k, v in PASSIVE_PACKAGE.items() if k in name), None)
        if kind in ("R", "C") and pkg:
            word = {"R": "resistor", "C": "capacitor"}[kind]
            entry = (f"{word}, {'value not stated' if value == 'TBD' else value}", pkg)
        elif kind == "L" and pkg:
            entry = (f"ferrite bead, {value.replace('@', ' at ')}", pkg)
    if entry is None:
        raise SystemExit(f"no parts-list entry for {value} ({name})")
    return entry if fitted else (f"{entry[0]}, {NOT_FITTED}", entry[1])


def mm(v):
    return pcbnew.ToMM(v)


def geoms(g):
    if g.is_empty:
        return []
    return [x for x in getattr(g, "geoms", [g]) if not x.is_empty and x.area > 0]


def polyset_to_shapely(ps):
    out = []
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        shell = [(mm(o.CPoint(j).x), mm(o.CPoint(j).y)) for j in range(o.PointCount())]
        holes = []
        for h in range(ps.HoleCount(i)):
            hc = ps.Hole(i, h)
            holes.append([(mm(hc.CPoint(j).x), mm(hc.CPoint(j).y)) for j in range(hc.PointCount())])
        if len(shell) >= 3:
            out.append(Polygon(shell, holes).buffer(0))
    return unary_union(out) if out else Polygon()


def fab_shapes(fp, layer):
    lines, pts = [], []
    g = fp.GraphicalItems()
    for k in range(g.size()):
        s = g[k].Cast()
        if s.GetLayer() != layer or s.GetClass() != "PCB_SHAPE":
            continue
        if s.GetShape() == pcbnew.SHAPE_T_CIRCLE:
            c, r = s.GetCenter(), mm(s.GetRadius())
            ring = [(mm(c.x) + r * math.cos(a / 16 * math.pi), mm(c.y) + r * math.sin(a / 16 * math.pi)) for a in range(33)]
            lines.append(LineString(ring))
            pts += ring
        elif s.GetShape() == pcbnew.SHAPE_T_RECT:
            cs = [(mm(p.x), mm(p.y)) for p in s.GetCorners()]
            lines.append(LineString(cs + cs[:1]))
            pts += cs
        elif s.GetShape() == pcbnew.SHAPE_T_ARC:
            a, m_, e = s.GetStart(), s.GetArcMid(), s.GetEnd()
            seg = [(mm(a.x), mm(a.y)), (mm(m_.x), mm(m_.y)), (mm(e.x), mm(e.y))]
            lines.append(LineString(seg))
            pts += seg
        elif s.GetShape() == pcbnew.SHAPE_T_POLY:
            poly = polyset_to_shapely(s.GetPolyShape())
            for gg in geoms(poly):
                lines.append(LineString(list(gg.exterior.coords)))
                pts += list(gg.exterior.coords)
        else:
            seg = [(mm(s.GetStart().x), mm(s.GetStart().y)), (mm(s.GetEnd().x), mm(s.GetEnd().y))]
            if seg[0] != seg[1]:
                lines.append(LineString(seg))
            pts += seg
    return lines, pts


class UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb


def main():
    tmp = Path(tempfile.mkdtemp())
    pcb_path = tmp / "board.kicad_pcb"
    pcb_path.write_bytes(lzma.decompress(PCB_XZ.read_bytes()))
    board = pcbnew.LoadBoard(str(pcb_path))
    shutil.rmtree(tmp)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    assert board.GetCopperLayerCount() == 6
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline, True)
    edge = polyset_to_shapely(outline)
    x0, y0, x1, y1 = edge.bounds
    bw, bh = x1 - x0, y1 - y0

    def view(x, y, side):               # mm as seen in the view of `side`, X right, Y up, origin lower left
        fx, fy = x - x0, y1 - y
        return (bw - fx if side == "bottom" else fx), fy

    def px(x, y, side):
        u, v = view(x, y, side)
        return ((u + MARGIN) * SCALE, (bh - v + MARGIN) * SCALE)

    # ------------------------------------------------------------------ parts, pads, copper
    parts, items, holes_only = {}, [], []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        name = fp.GetFPIDAsString().split(":", 1)[-1]
        numbered = [p for p in fp.Pads() if p.GetNumber()]
        rule = rule_of(name)
        if not numbered:
            continue                                   # logos and labels: no part
        side = "bottom" if fp.IsFlipped() else "top"
        lines, pts = fab_shapes(fp, pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab)
        body = unary_union(list(polygonize(unary_union(lines)))) if lines else Polygon()
        if body.area < 0.05 and len(pts) >= 3:
            body = MultiPoint(pts).convex_hull
        if body.area < 0.05 and rule != "single":
            body = polyset_to_shapely(fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)).convex_hull
        # Fitted unless the layout marks it do-not-populate (or leaves it out of both the parts list and the
        # placement files). A part that is not fitted has no body: only its pads are drawn.
        fitted = not (fp.IsDNP() or (fp.IsExcludedFromBOM() and fp.IsExcludedFromPosFiles()))
        if body.area < 0.05 or rule == "single" or not fitted:
            body = Polygon()
        pos = fp.GetPosition()
        parts[ref] = {"ref": ref, "side": side, "name": name, "value": fp.GetValue(), "body": body, "rule": rule,
                      "fitted": fitted, "sheet": SHEETS["/".join(fp.GetPath().AsString().split("/")[:-1])],
                      "lines": lines, "centre": (mm(pos.x), mm(pos.y)), "orient": fp.GetOrientationDegrees(),
                      "pads": {}, "first": "A01" if rule == "grid" else "1"}
        for pad in fp.Pads():
            num = pad.GetNumber()
            c = pad.GetPosition()
            hole = None
            if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) and pad.GetDrillSize().x > 0:
                hole = Point(mm(c.x), mm(c.y)).buffer(mm(min(pad.GetDrillSize().x, pad.GetDrillSize().y)) / 2)
            if not num:
                if hole is not None:
                    holes_only.append(hole)
                continue
            polys = {}
            for vname, layer in VIEWS:
                if pad.IsOnLayer(layer) and pad.FlashLayer(layer):
                    poly = polyset_to_shapely(pad.GetEffectivePolygon(layer, pcbnew.ERROR_INSIDE))
                    if not poly.is_empty:
                        polys[vname] = poly
            if not polys:
                continue
            parts[ref]["pads"].setdefault(num, []).append({"polys": polys, "centre": (mm(c.x), mm(c.y))})
            items.append({"kind": "pad", "ref": ref, "num": num, "net": pad.GetNetname(), "polys": polys, "hole": hole})
    for t in board.GetTracks():
        cls = t.GetClass()
        if cls == "PCB_VIA":
            c = t.GetPosition()
            polys = {}
            for vname, layer in VIEWS:
                if t.FlashLayer(layer):
                    polys[vname] = Point(mm(c.x), mm(c.y)).buffer(mm(t.GetWidth(layer)) / 2)
            items.append({"kind": "via", "net": t.GetNetname(), "polys": polys,
                          "hole": Point(mm(c.x), mm(c.y)).buffer(mm(t.GetDrillValue()) / 2)})
        else:
            vname = next((s for s, layer in VIEWS if t.GetLayer() == layer), None)
            if vname is None:
                continue
            if cls == "PCB_ARC":
                a, m_, e = t.GetStart(), t.GetMid(), t.GetEnd()
                line = LineString([(mm(a.x), mm(a.y)), (mm(m_.x), mm(m_.y)), (mm(e.x), mm(e.y))])
            else:
                a, e = t.GetStart(), t.GetEnd()
                line = LineString([(mm(a.x), mm(a.y)), (mm(e.x), mm(e.y))])
            w = mm(t.GetWidth()) / 2
            poly = line.buffer(w) if line.length > 0 else Point(line.coords[0]).buffer(w)
            items.append({"kind": "track", "net": t.GetNetname(), "polys": {vname: poly}})
    for z in board.Zones():
        if z.GetIsRuleArea():
            continue
        for vname, layer in VIEWS:
            if z.IsOnLayer(layer):
                for island in geoms(polyset_to_shapely(z.GetFilledPolysList(layer))):
                    items.append({"kind": "zone", "net": z.GetNetname(), "polys": {vname: island}})

    # Pin names. A pad touching a larger pad of the same part and net is one terminal with it: its pin is named by
    # the larger pad's number, and its own number is an alias.
    aliases = {}
    for ref, p in parts.items():
        nums = list(p["pads"])
        pad_net = {it["num"]: it["net"] for it in items if it["kind"] == "pad" and it["ref"] == ref}
        for a in nums:
            for b in nums:
                if a == b or pad_net.get(a) != pad_net.get(b):
                    continue
                pa, pb = p["pads"][a][0], p["pads"][b][0]
                sa = next(iter(pa["polys"]))
                if sa in pb["polys"] and pa["polys"][sa].distance(pb["polys"][sa]) < 1e-3 \
                        and pa["polys"][sa].area < pb["polys"][sa].area:
                    aliases.setdefault(ref, {})[a] = b
    for ref, m in aliases.items():
        for a in list(m):
            while m[a] in m:
                m[a] = m[m[a]]

    def pin_of(ref, num):
        return (ref, aliases.get(ref, {}).get(num, num))

    pin_net = {}
    for it in items:
        if it["kind"] == "pad":
            pin = pin_of(it["ref"], it["num"])
            it["pin"] = pin
            if pin in pin_net and pin_net[pin] != it["net"]:
                raise SystemExit(f"pin {pin} on two nets")
            pin_net[pin] = it["net"]

    def pad_view_poly(d, side):
        return d["polys"].get(side) or next(iter(d["polys"].values()))

    # ------------------------------------------------------------------ pin-1 marks
    marks = {s: [] for s in OUTER}
    for ref, p in parts.items():
        if p["rule"] not in ("chip", "row", "diode", "grid") or p["first"] not in p["pads"]:
            continue
        side = p["side"]
        pad1 = p["pads"][p["first"]][0]
        c1 = Point(pad1["centre"])
        body = p["body"]
        if p["rule"] == "diode" and not body.is_empty and "2" in p["pads"]:
            other = Point(p["pads"]["2"][0]["centre"])
            ux, uy = other.x - c1.x, other.y - c1.y
            n = math.hypot(ux, uy)
            ux, uy = ux / n, uy / n
            proj = [(x - c1.x) * ux + (y - c1.y) * uy for x, y in body.exterior.coords]
            lo = min(proj) + 0.06
            strip = Polygon([(c1.x + ux * a - uy * 5, c1.y + uy * a + ux * 5) for a in (lo, lo + BAR_W)]
                            + [(c1.x + ux * a + uy * 5, c1.y + uy * a - ux * 5) for a in (lo + BAR_W, lo)])
            shape = body.buffer(-0.05).intersection(strip)
            marks[side].append((shape, "bar", ref))
            p["mark"] = shape
            continue
        inner = body.buffer(-(MARK_R + 0.08)) if not body.is_empty else Polygon()
        if not inner.is_empty and p["rule"] == "chip":
            # Next to pin 1: beside its pad if that leaves pin 1 clearly the nearest pad, else in the body's corner
            # nearest pin 1 (read with the anticlockwise rule).
            bx0, by0, bx1, by1 = body.bounds
            corner = min(((bx0, by0), (bx0, by1), (bx1, by0), (bx1, by1)), key=lambda q: c1.distance(Point(q)))
            spot = nearest_points(inner, Point(corner))[0]
            rim = rim_pads(p, True) or rim_pads(p, False)
            edge_in = body.buffer(-(MARK_R + 0.03))
            beside = nearest_points(edge_in if not edge_in.is_empty else inner, c1)[0]
            dist = sorted((q.distance(beside), num) for num, q in rim)
            d2 = next((d for d, num in dist if num != "1"), 99.0)
            if dist and dist[0][1] == "1" and d2 >= max(1.4 * dist[0][0], dist[0][0] + 0.15) + 0.02:
                spot = beside
        elif not inner.is_empty:
            ring_pads = rim_pads(p, False)
            own1 = unary_union([q for num, q in ring_pads if num == p["first"]])
            rest = unary_union([q for num, q in ring_pads if num != p["first"]])
            minx, miny, maxx, maxy = inner.bounds
            best = None
            for i in range(int((maxx - minx) / 0.05) + 1):
                for j in range(int((maxy - miny) / 0.05) + 1):
                    q = Point(minx + i * 0.05, miny + j * 0.05)
                    if not inner.contains(q):
                        continue
                    score = rest.distance(q) - 3.0 * own1.distance(q)
                    if best is None or score > best[0]:
                        best = (score, q)
            spot = best[1]
        else:                                    # no body: beside pad 1, away from the part's middle
            cx, cy = p["centre"]
            dx, dy = c1.x - cx, c1.y - cy
            n = math.hypot(dx, dy) or 1.0
            minx, miny, maxx, maxy = pad_view_poly(pad1, side).bounds
            reach = math.hypot(maxx - minx, maxy - miny) / 2 + MARK_R + 0.15
            spot = Point(c1.x + dx / n * reach, c1.y + dy / n * reach)
        shape = spot.buffer(MARK_R)
        marks[side].append((shape, "dot", ref))
        p["mark"] = shape

    # ------------------------------------------------------------------ numbering rules, checked per part
    def check_rule(p):
        """None when the part's real pad numbers follow its rule, else the reason. Sets p['mid'] (pad keys under
        the middle of a chip, never graded)."""
        side, rule = p["side"], p["rule"]
        p["mid"] = set()
        pads = {}
        for num, lst in p["pads"].items():
            for k, d in enumerate(lst):
                poly = pad_view_poly(d, side)
                u, v = view(*d["centre"], side)
                pxs = [view(x, y, side) for x, y in poly.exterior.coords] if poly.geom_type == "Polygon" else \
                    [view(x, y, side) for g in geoms(poly) for x, y in g.exterior.coords]
                us, vs = [q[0] for q in pxs], [q[1] for q in pxs]
                pads[(num, k)] = {"num": pin_of(p["ref"], num)[1], "poly": poly, "c": (u, v), "area": poly.area,
                                  "ext": (min(us), max(us), min(vs), max(vs))}
        if rule == "none":
            return "no numbering rule for this part"
        if rule == "either":
            return None if sorted(d["num"] for d in pads.values()) == ["1", "2"] else "two-pin part not numbered 1, 2"
        if rule == "single":
            return None if [d["num"] for d in pads.values()] == ["1"] else "single pad not numbered 1"
        if "mark" not in p:
            return "no pin 1 to mark"
        mark = p["mark"].centroid
        rim = rim_pads(p, rule == "chip") or rim_pads(p, False)
        dist = sorted((poly.distance(mark), num) for num, poly in rim)
        d1 = dist[0][0]
        d2 = next((d for d, num in dist if num != p["first"]), 99.0)
        clear = dist[0][1] == p["first"] and d2 >= max(1.4 * d1, d1 + 0.15)
        cx, cy = view(*p["centre"], side)
        if not clear and rule == "chip":
            def ang(q):
                u, v = view(q.x, q.y, side)
                return math.atan2(v - cy, u - cx)
            a_dot = ang(mark)
            turn = sorted(((ang(poly.centroid) - a_dot) % (2 * math.pi), num) for num, poly in rim)
            first, last = turn[0], turn[-1]
            if first[1] != "1" or dist[0][1] not in ("1", last[1]):
                return f"dot not at pin 1's corner (first anticlockwise {first[1]}, nearest {dist[0][1]})"
            if min(first[0], 2 * math.pi - last[0]) < math.radians(8):
                return "dot too close in angle to a corner pin"
            p["mark_how"] = "corner"
        elif not clear:
            return f"mark not clearly nearest pin 1 ({dist[0][1]} at {d1:.2f}, next {d2:.2f} mm)"
        else:
            p["mark_how"] = "nearest"
        p["mark_margin_mm"] = [round(d1, 2), round(d2, 2)]
        near = min((k for k in pads if pads[k]["num"] == p["first"]), key=lambda k: pads[k]["poly"].distance(mark))
        predicted = {}
        if rule == "grid":
            # A01 next to the dot; letters step across the short side, numbers along the long side, from A01.
            c0 = pads[near]["c"]
            us = sorted({round(d["c"][0], 2) for d in pads.values()})
            vs = sorted({round(d["c"][1], 2) for d in pads.values()})
            lng, sht = (0, 1) if len(us) > len(vs) else (1, 0)
            axes = (us, vs)
            for k, d in pads.items():
                i_l = sorted(axes[lng], key=lambda a: abs(a - c0[lng])).index(round(d["c"][lng], 2))
                i_s = sorted(axes[sht], key=lambda a: abs(a - c0[sht])).index(round(d["c"][sht], 2))
                predicted[k] = f"{'ABCDEFGH'[i_s]}{i_l + 1:02d}"
        if rule == "diode":
            if len(pads) != 2:
                return "diode without two pads"
            for k in pads:
                predicted[k] = "1" if k == near else "2"
        elif rule == "row":
            c0 = pads[near]["c"]
            for i, k in enumerate(sorted(pads, key=lambda k: math.dist(pads[k]["c"], c0))):
                predicted[k] = str(i + 1)
        elif rule == "chip":
            if abs(p["orient"] / 90 - round(p["orient"] / 90)) > 1e-6:
                return "chip not square to the board"
            us = [pads[k]["c"][0] for k in pads]
            vs = [pads[k]["c"][1] for k in pads]
            tol = 0.05
            sides = {}
            for k, d in pads.items():
                u, v = d["c"]
                cand = []
                if abs(u - min(us)) < tol:
                    cand.append("L")
                if abs(u - max(us)) < tol:
                    cand.append("R")
                if abs(v - min(vs)) < tol:
                    cand.append("B")
                if abs(v - max(vs)) < tol:
                    cand.append("T")
                if not cand:
                    p["mid"].add(k)
                    continue
                e = d["ext"]
                wu, wv = e[1] - e[0], e[3] - e[2]
                if len(cand) > 1:
                    if wu > wv * 1.15:
                        cand = [c for c in cand if c in "LR"] or cand
                    elif wv > wu * 1.15:
                        cand = [c for c in cand if c in "TB"] or cand
                if len(cand) > 1:
                    count = {c: sum(1 for kk, dd in pads.items()
                                    if (c == "L" and abs(dd["c"][0] - min(us)) < tol) or
                                    (c == "R" and abs(dd["c"][0] - max(us)) < tol) or
                                    (c == "B" and abs(dd["c"][1] - min(vs)) < tol) or
                                    (c == "T" and abs(dd["c"][1] - max(vs)) < tol)) for c in cand}
                    cand = sorted(cand, key=lambda c: -count[c])
                sides.setdefault(cand[0], []).append(k)
            if not sides:
                return "no pads round the chip"
            mu, mv = (min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2
            slots = []                          # (angle, side, t, covering pad keys)
            for sname, keys in sides.items():
                along = 1 if sname in "LR" else 0          # coordinate index along the side
                fixed = {"L": min(us), "R": max(us), "B": min(vs), "T": max(vs)}[sname]
                cs = sorted({round(pads[k]["c"][along], 4) for k in keys})
                widths = {k: pads[k]["ext"][2 * along + 1] - pads[k]["ext"][2 * along] for k in keys}
                if len(cs) == 1:
                    pitch, anchor = None, cs[0]
                else:
                    pitch = min(b - a for a, b in zip(cs, cs[1:]) if b - a > 1e-3)
                    anchor = pads[min(keys, key=lambda k: widths[k])]["c"][along]
                lo = min(pads[k]["ext"][2 * along] for k in keys)
                hi = max(pads[k]["ext"][2 * along + 1] for k in keys)
                ts = [anchor] if pitch is None else \
                    [anchor + i * pitch for i in range(int(math.floor((lo - anchor) / pitch)) - 1,
                                                       int(math.ceil((hi - anchor) / pitch)) + 2)
                     if lo - 1e-6 <= anchor + i * pitch <= hi + 1e-6]
                for t in ts:
                    cover = [k for k in keys if pads[k]["ext"][2 * along] - 1e-6 <= t <= pads[k]["ext"][2 * along + 1] + 1e-6]
                    pu, pv = (fixed, t) if along == 1 else (t, fixed)
                    slots.append((math.atan2(pv - mv, pu - mu), sname, t, cover))
            slots.sort(key=lambda s: s[0])
            n = len(slots)
            starts = [i for i in range(n) if near in slots[i][3] and near not in slots[i - 1][3]]
            if len(starts) != 1:
                return "pin 1 does not start one run of positions"
            order = slots[starts[0]:] + slots[:starts[0]]
            for i, s in enumerate(order):
                for k in s[3]:
                    predicted.setdefault(k, str(i + 1))
            for k in pads:
                if k not in p["mid"] and k not in predicted:
                    return f"pad {k} on no position"
        wrong = sorted(f"{pads[k]['num']}->{predicted[k]}" for k in pads
                       if k not in p["mid"] and predicted.get(k) != pads[k]["num"])
        return f"rule {rule} misnumbers {wrong[:8]}" if wrong else None

    rule_failures = {}
    for ref, p in parts.items():
        err = check_rule(p)
        p["numbered"] = err is None
        if err:
            rule_failures[ref] = err

    # ------------------------------------------------------------------ designators, placed clear of copper
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(round(FONT_MM * SCALE)))
    hard = {s: [] for s in OUTER}
    soft = {s: [] for s in OUTER}
    for it in items:
        for s, poly in it["polys"].items():
            if s in OUTER:
                (soft if it["kind"] == "zone" else hard)[s].append(poly)
        if it.get("hole") is not None:
            for s in OUTER:
                hard[s].append(it["hole"])
    under = {s: unary_union([p["body"] for p in parts.values() if p["side"] == s]) for s in OUTER}
    hard_raw = {s: unary_union(hard[s]).difference(under[s]) for s in OUTER}
    hard_u = {s: hard_raw[s].buffer(0.06) for s in OUTER}
    soft_u = {s: unary_union(soft[s]).difference(under[s]) for s in OUTER}
    pad_u = {s: unary_union([it["polys"][s] for it in items if it["kind"] == "pad" and s in it["polys"]]).difference(under[s])
             for s in OUTER}
    on_board = prep(edge.buffer(-0.15))        # designators lie wholly on the board, never on the page around it

    def region(p):
        if not p["body"].is_empty:
            return p["body"]
        return unary_union([pad_view_poly(d, p["side"]) for lst in p["pads"].values() for d in lst]).convex_hull

    regions = {r: region(p) for r, p in parts.items()}
    labels = {s: [] for s in OUTER}
    over_copper, unplaced = [], []
    for ref in sorted(parts, key=lambda r: regions[r].area):
        p = parts[ref]
        side = p["side"]
        l_, t_, r_, b_ = font.getbbox(ref, anchor="mm")
        w, h = (r_ - l_) / SCALE + 0.08, (b_ - t_) / SCALE + 0.08
        own = regions[ref]
        others = [regions[r2] for r2, q in parts.items() if r2 != ref and q["side"] == side]
        kin = [regions[r2] for r2, q in parts.items() if r2 != ref and q["side"] == side
               and r2.rstrip("0123456789") == ref.rstrip("0123456789")]
        near_others = [o for o in others if o.distance(own) < 6.0]
        near_kin = [o for o in kin if o.distance(own) < 6.0]
        blocked = unary_union([o.buffer(0.06) for o in near_others] + [b.buffer(0.08) for b, _r in labels[side]]
                              + [m.buffer(0.08) for m, _k, _r in marks[side]])
        blocked_p, soft_p, hard_p = prep(blocked), prep(soft_u[side]), prep(hard_u[side])
        cx, cy = own.representative_point().coords[0]
        cands = []
        for i in range(-20, 21):
            for j in range(-20, 21):
                bx, by = cx + i * 0.2, cy + j * 0.2
                cand = box(bx - w / 2, by - h / 2, bx + w / 2, by + h / 2)
                if not on_board.contains(cand) or blocked_p.intersects(cand):
                    continue
                d_own = cand.distance(own)
                if d_own > 3.0 or any(cand.distance(o) < d_own + 0.25 for o in near_kin):
                    continue
                nearest = all(cand.distance(o) >= d_own + 0.12 for o in near_others)
                clear = not hard_p.intersects(cand)
                cost = 0.0 if clear else cand.intersection(hard_raw[side]).area + 4 * cand.intersection(pad_u[side]).area
                cands.append({"d": d_own, "nearest": nearest, "clear": clear, "cost": cost,
                              "zone": soft_p.intersects(cand), "far": math.hypot(bx - cx, by - cy), "box": cand})
        tiers = [(lambda c: c["clear"] and c["nearest"] and c["d"] <= 1.2, lambda c: (c["d"], c["zone"], c["far"])),
                 (lambda c: c["clear"] and c["d"] <= 1.2, lambda c: (c["d"], c["zone"], c["far"])),
                 (lambda c: c["nearest"] and c["d"] <= 0.8, lambda c: (c["cost"], c["d"], c["far"])),
                 (lambda c: c["clear"], lambda c: (c["d"], c["zone"], c["far"])),
                 (lambda c: True, lambda c: (c["cost"], c["d"], c["far"]))]
        best = None
        for ok, key in tiers:
            pool = [c for c in cands if ok(c)]
            if pool:
                best = min(pool, key=key)
                break
        if best is None:
            unplaced.append(ref)            # no room for it: the part's pins are not graded
            continue
        if not best["clear"]:
            over_copper.append(ref)
        labels[side].append((best["box"], ref))

    # Every designator is printed whole, at full contrast, on the board: its box (the font's own extent plus a margin)
    # lies inside the outline, and no other designator, mark or other part's body touches it, so none is clipped.
    for side in OUTER:
        for k, (b, ref) in enumerate(labels[side]):
            assert edge.buffer(-0.15).contains(b), f"designator {ref} leaves the board"
            assert all(not b.intersects(b2) for j, (b2, _r) in enumerate(labels[side]) if j != k), ref
            assert not any(b.intersects(m) for m, _k, _r in marks[side]), ref
            assert not any(b.intersects(regions[r2]) for r2, q in parts.items() if r2 != ref and q["side"] == side), ref

    # ------------------------------------------------------------------ what covers the copper, and shown copper
    covered = {s: Polygon() for s, _l in VIEWS}
    for s in OUTER:
        covered[s] = unary_union([p["body"] for p in parts.values() if p["side"] == s]
                                 + [b for b, _r in labels[s]] + [m for m, _k, _r in marks[s]]).buffer(PX)
    cov_p = {s: prep(c) for s, c in covered.items()}

    def shown(poly, side):
        if covered[side].is_empty or not cov_p[side].intersects(poly):
            v = poly
        else:
            v = poly.difference(covered[side])
        v = v.buffer(-PX).buffer(PX)
        return [g for g in geoms(v) if g.area >= 4 * PX * PX]

    pieces = []                                  # (item index, view, polygon)
    for i, it in enumerate(items):
        it["pieces"] = {}
        for s, poly in it["polys"].items():
            it["pieces"][s] = []
            for g in shown(poly, s):
                it["pieces"][s].append(len(pieces))
                pieces.append((i, s, g))

    uf = UF()
    by_net_side = {}
    for k, (i, s, g) in enumerate(pieces):
        uf.find(k)
        if items[i]["net"]:
            by_net_side.setdefault((items[i]["net"], s), []).append(k)
    for (net, s), ks in by_net_side.items():
        tree = STRtree([pieces[k][2] for k in ks])
        for a, ka in enumerate(ks):
            ga = pieces[ka][2]
            for b in tree.query(ga):
                kb = ks[int(b)]
                if kb <= ka or pieces[ka][0] == pieces[kb][0]:
                    continue
                gb = pieces[kb][2]
                if ga.distance(gb) < 1e-6 and ga.intersection(gb.buffer(PX / 2)).area >= PX * PX:
                    uf.union(ka, kb)
    hole_shown = {}
    for i, it in enumerate(items):
        if it["kind"] == "via":
            hole_shown[i] = {s for s, _l in VIEWS
                             if it["hole"].difference(covered[s]).area >= 0.5 * it["hole"].area}
            ks = [k for s in hole_shown[i] for k in it["pieces"].get(s, [])]
            for k in ks[1:]:
                uf.union(k, ks[0])
    pin_pieces = {}
    for it in items:
        if it["kind"] == "pad":
            for s in it["pieces"]:
                pin_pieces.setdefault(it["pin"], []).extend(it["pieces"][s])
    for pin, ks in pin_pieces.items():
        for k in ks[1:]:
            uf.union(k, ks[0])

    # ------------------------------------------------------------------ views: class maps, then rendering
    W = int(round((bw + 2 * MARGIN) * SCALE))
    H = int(round((bh + 2 * MARGIN) * SCALE))
    rng = np.random.default_rng(SEED)

    def pxs(x, y, side):                # supersampled pixel coordinates
        u, v = px(x, y, side)
        return (u * SS, v * SS)

    def draw_poly(d, poly, side, fill, hole_fill):
        for g in geoms(poly):
            d.polygon([pxs(x, y, side) for x, y in g.exterior.coords], fill=fill)
            for hole in g.interiors:
                d.polygon([pxs(x, y, side) for x, y in hole.coords], fill=hole_fill)

    font_ss = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(round(FONT_MM * SCALE * SS)))

    net_ids = {n: k + 1 for k, n in enumerate(sorted({it["net"] for it in items if it["net"]}))}
    cls_maps, net_maps, imgs = {}, {}, {}
    body_index = {}
    for k, (ref, p) in enumerate(sorted(parts.items())):
        body_index[ref] = k + 1
    for side, _layer in VIEWS:
        outer = side in OUTER
        # Drawn SS times finer than the view: the view is the average of each SS x SS block, the class and net
        # maps of the proof are the block centres (the geometry sampled at pixel centres).
        cimg = Image.new("L", (W * SS, H * SS), 0)
        cd = ImageDraw.Draw(cimg)
        cd.fontmode = "1"                           # no anti-aliasing: every pixel keeps a class
        nimg = Image.new("I", (W * SS, H * SS), 0)
        nd = ImageDraw.Draw(nimg)
        bimg = Image.new("I", (W * SS, H * SS), 0)  # which part's body
        bd = ImageDraw.Draw(bimg)
        draw_poly(cd, edge, side, 1, 0)
        for kind, cls in (("zone", 2), ("track", 2), ("via", 2), ("pad", 3 if outer else 2)):
            for it in items:
                if it["kind"] == kind and side in it["polys"]:
                    draw_poly(cd, it["polys"][side], side, cls, 1)
                    draw_poly(nd, it["polys"][side], side, net_ids.get(it["net"], -1), 0)
        for it in items:
            if it.get("hole") is not None:
                draw_poly(cd, it["hole"], side, 4, 4)
                draw_poly(nd, it["hole"], side, 0, 0)
        for hole in holes_only:
            draw_poly(cd, hole, side, 4, 4)
            draw_poly(nd, hole, side, 0, 0)
        if outer:
            for ref, p in parts.items():
                if p["side"] != side or p["body"].is_empty:
                    continue
                draw_poly(cd, p["body"], side, 5, 5)
                draw_poly(bd, p["body"], side, body_index[ref], body_index[ref])
                for g in geoms(p["body"]):
                    cd.line([pxs(x, y, side) for x, y in g.exterior.coords], fill=6, width=SS)
                for ln in p["lines"]:
                    seg = ln.intersection(p["body"].buffer(0.01))
                    for part_ln in getattr(seg, "geoms", [seg]):
                        if part_ln.geom_type == "LineString" and part_ln.length > 0:
                            cd.line([pxs(x, y, side) for x, y in part_ln.coords], fill=6, width=SS)
            for shape, _kind, _ref in marks[side]:
                draw_poly(cd, shape, side, 7, 7)
            for b, ref in labels[side]:
                c = b.centroid
                cd.text(pxs(c.x, c.y, side), ref, fill=7, font=font_ss, anchor="mm")
        cls_ss = np.array(cimg)
        del cimg, cd
        cls_maps[side] = cls_ss[SS // 2::SS, SS // 2::SS].copy()
        net_maps[side] = np.array(nimg)[SS // 2::SS, SS // 2::SS].copy()
        del nimg, nd
        imgs[side] = render(cls_ss, np.array(bimg), parts, body_index, outer, rng)
        del cls_ss, bimg, bd
        # The view's title, in the page margin above the board (dark print on the page, never on the board).
        titled = Image.fromarray(imgs[side])
        ImageDraw.Draw(titled).text((MARGIN * SCALE, MARGIN * SCALE / 2), TITLES[side], fill=(52, 52, 56),
                                    font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                                                            int(1.0 * SCALE)), anchor="lm")
        imgs[side] = np.array(titled)
        del titled
        out = TASK / "environment" / "views" / f"{side}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(imgs[side]).save(out, optimize=True)

    # ------------------------------------------------------------------ pixel proof on the final images
    read = {s: read_classes(imgs[s], s in OUTER, parts) for s, _l in VIEWS}
    comp, pad_comp = {}, {}
    shorts = []
    for side, _l in VIEWS:
        copper = np.isin(read[side], (2, 3))
        lab8, n8 = ndi.label(copper, structure=np.ones((3, 3)))
        netm = net_maps[side].copy()
        netm[~np.isin(cls_maps[side], (2, 3))] = 0
        flat_l, flat_n = lab8.ravel(), netm.ravel()
        sel = (flat_l > 0) & (flat_n != 0)
        pairs = np.unique(np.stack([flat_l[sel], flat_n[sel]], 1), axis=0)
        cnt = np.bincount(pairs[:, 0], minlength=n8 + 1)
        objs = ndi.find_objects(lab8)
        for k in np.nonzero(cnt > 1)[0]:
            sl = objs[k - 1]
            nn = pairs[pairs[:, 0] == k][:, 1].tolist()
            cnts = {int(n): int(((lab8[sl] == k) & (netm[sl] == n)).sum()) for n in nn}
            shorts.append((side, int(k), [sl[1].start, sl[0].start, sl[1].stop, sl[0].stop], cnts))
        comp[side] = lab8                    # joins follow the same 8-connected patches the short check proved
        pad_comp[side], _ = ndi.label(read[side] == 3 if side in OUTER else read[side] == 2, structure=np.ones((3, 3)))
    if shorts:
        raise SystemExit(f"read copper of two nets touches in the views: {len(shorts)} patches, e.g. {shorts[:5]}")

    def raster(poly, side):
        mask = Image.new("1", (W, H), 0)
        md = ImageDraw.Draw(mask)
        for g in geoms(poly):
            md.polygon([px(x, y, side) for x, y in g.exterior.coords], fill=1)
            for hole in g.interiors:
                md.polygon([px(x, y, side) for x, y in hole.coords], fill=0)
        return np.nonzero(np.array(mask))

    puf = UF()
    pin_px, pin_padc = {}, {}
    for it in items:
        if it["kind"] != "pad":
            continue
        for s, ks in it["pieces"].items():
            want = 3 if s in OUTER else 2
            for k in ks:
                rr, cc = raster(pieces[k][2], s)
                g = read[s][rr, cc] == want
                pin_px.setdefault(it["pin"], set()).update((s, int(c)) for c in np.unique(comp[s][rr[g], cc[g]]) if c)
                pin_padc.setdefault(it["pin"], set()).update((s, int(c)) for c in np.unique(pad_comp[s][rr[g], cc[g]]) if c)
    for pin, cs in pin_px.items():
        cs = sorted(cs)
        for c in cs[1:]:
            puf.union(c, cs[0])
    for i, it in enumerate(items):
        if it["kind"] == "via" and hole_shown[i]:
            found = []
            for s in hole_shown[i]:
                if s not in it["polys"]:
                    continue
                ring = it["polys"][s].difference(it["hole"]).difference(covered[s])
                rr, cc = raster(ring, s)
                found += [(s, int(c)) for c in np.unique(comp[s][rr, cc]) if c]
            for c in found[1:]:
                puf.union(c, found[0])

    # ------------------------------------------------------------------ which pins can be identified
    merged = set()
    for ref, p in parts.items():
        own = [pin for pin in pin_padc if pin[0] == ref]
        for a in own:
            for b in own:
                if a < b and pin_padc[a] & pin_padc[b]:
                    merged |= {a, b}
    labelled = {r for s_ in OUTER for _b, r in labels[s_]}
    identifiable, reasons = set(), {}
    for pin in pin_net:
        ref = pin[0]
        p = parts[ref]
        pads = [it for it in items if it["kind"] == "pad" and it["pin"] == pin]
        mid_only = p["rule"] == "chip" and p.get("numbered") and all(
            any(k in p["mid"] for k in [(it["num"], j) for j in range(len(p["pads"][it["num"]]))]) for it in pads)
        seen = [(sum(g.area for g in geoms(poly.difference(covered[s]))), poly.area)
                for it in pads for s, poly in it["polys"].items() if poly.area > 0]
        share = max((a / b for a, b in seen if a >= PAD_MIN_AREA), default=0)
        if not p["numbered"]:
            reasons[pin] = "part not numbered from marks: " + rule_failures.get(ref, "")
        elif mid_only:
            reasons[pin] = "pad under the middle of a chip"
        elif share < PAD_MIN_VISIBLE or not pin_px.get(pin):
            reasons[pin] = f"pad hidden ({share:.0%} of it shows)"
        elif pin in merged:
            reasons[pin] = "pad merged with another pin's pad in the view"
        elif ref not in labelled:
            reasons[pin] = "designator not drawn"
        else:
            identifiable.add(pin)

    # ------------------------------------------------------------------ graded groups
    geo_groups = {}
    for pin, ks in pin_pieces.items():
        if ks and pin in identifiable and pin_net[pin]:
            geo_groups.setdefault(uf.find(ks[0]), set()).add(pin)
    groups, split_by_pixels = [], 0
    for g in geo_groups.values():
        by_px = {}
        for pin in g:
            by_px.setdefault(puf.find(sorted(pin_px[pin])[0]), set()).add(pin)
        if len(by_px) > 1:
            split_by_pixels += 1
        for sub in by_px.values():
            assert len({pin_net[q] for q in sub}) == 1, sub
            if len(sub) >= 2:
                groups.append(sorted(sub))
    groups.sort(key=lambda g: (-len(g), g))
    # Groups the author could not follow by eye in the final views (see EYE_TRACE) are not graded.
    dropped = [g for g in groups if any(tuple(q) in NOT_FOLLOWED_BY_EYE for q in g)]
    assert len(dropped) == len(NOT_FOLLOWED_BY_EYE), dropped
    groups = [g for g in groups if g not in dropped]
    for g in groups:
        for pin in g:
            assert pin in identifiable and pin_px[pin] and pin[0] in labelled and pin not in merged, pin
            assert parts[pin[0]]["numbered"], pin
        assert len({uf.find(pin_pieces[q][0]) for q in g}) == 1, g
        assert len({puf.find(sorted(pin_px[q])[0]) for q in g}) == 1, g
    write_group_paths(groups, parts, pin_net, puf, pin_px, items, pieces, uf, pin_pieces, px)

    # ------------------------------------------------------------------ answer key, solution, traps, notes
    nets = {}
    for pin, net in pin_net.items():
        if net:
            nets.setdefault(net, set()).add(pin)
    multi = {n: sorted(p) for n, p in nets.items() if len(p) >= 2}
    ref_pin_net = {}
    for (ref, num), net in pin_net.items():
        if net in multi and (ref, num) in identifiable:
            ref_pin_net.setdefault(ref, {})[num] = net
    two_pin = sorted(r for r, p in parts.items() if p["rule"] == "either" and p["numbered"])
    # Blocks. A net labelled on a sheet ("/<sheet>/<label>", "/<label>" on the root sheet) belongs to that sheet's
    # block; an unlabelled net to the sheet of most of its pins' parts. Ground and supply nets (named, but on no
    # sheet) feed every sheet: each is split into one block per sheet whose parts it joins, so a wrong rail pin sinks
    # one sheet's rail block, not the whole rail.
    sheet_names = {v: k for k, v in SHEETS.items()}

    def block_of(net, pin):
        if net.startswith("/"):
            sheet = net.rsplit("/", 1)[0].lstrip("/") or "Main sheet"
            assert sheet in sheet_names, net
            return sheet
        if net.startswith("Net-("):
            return None
        return f"{net} in {parts[pin[0]]['sheet']}"

    graded = []
    for g in groups:
        net = pin_net[g[0]]
        blocks = [block_of(net, q) for q in g]
        if None in blocks:
            votes = [parts[q[0]]["sheet"] for q in g]
            blocks = [max(votes, key=lambda v: (votes.count(v), -votes.index(v)))] * len(g)
        order = sorted(range(len(g)), key=lambda i: (blocks.index(blocks[i]), i))   # each block's pins together
        graded.append({"net": net, "pins": [list(g[i]) for i in order], "pin_blocks": [blocks[i] for i in order]})
    sizes = {}
    for g in graded:
        for b in g["pin_blocks"]:
            sizes[b] = sizes.get(b, 0) + 1
    weights = block_weights(sizes)
    assert 15 <= len(weights) <= 25 and max(weights.values()) <= BLOCK_CAP + 1e-9, weights
    block_table = {b: {"weight": weights[b], "graded_pins": sizes[b]} for b in sorted(weights)}
    reference = {"pin_net": ref_pin_net, "groups": graded, "blocks": block_table, "two_pin_either_way": two_pin,
                 "aliases": {r: m for r, m in aliases.items() if r in ref_pin_net}}
    (TASK / "tests" / "verifier" / "reference.json").write_text(json.dumps(reference, indent=1) + "\n")
    answer = {"nets": [{"name": n, "terminals": [list(q) for q in multi[n]]} for n in sorted(multi)]}
    (TASK / "solution" / "answer.json").write_text(json.dumps(answer, indent=1) + "\n")
    (TASK / "solution" / "visible-groups.json").write_text(json.dumps({"nets": [
        {"name": f"G{k}", "terminals": sorted(g["pins"])} for k, g in enumerate(graded)]}, indent=1) + "\n")
    traps = find_traps(items, pieces, hole_shown, groups, pin_net, parts, uf, pin_pieces)
    # Clusters of two-pin parts that may be numbered either way, joined through graded groups made only of such
    # parts' pins: listed as separate nets, nothing fixes their numbering but each other, so the grader must accept
    # any consistent numbering of them.
    free = set(two_pin)
    cuf = UF()
    in_free_group = set()
    for g in groups:
        if all(q[0] in free for q in g):
            for q in g:
                in_free_group.add(q[0])
                cuf.union(q[0], g[0][0])
    clusters = {}
    for r in in_free_group:
        clusters.setdefault(cuf.find(r), set()).add(r)
    # A stray pin: an identifiable pin in no graded group, wrongly put into the net of a board net graded as several
    # groups. It must be charged once (one failing check), not once per group of that net.
    graded_pins = {q for g in groups for q in g}
    per_net = {}
    for g in groups:
        per_net.setdefault(pin_net[g[0]], []).append(g)
    into = min((n for n, gs in per_net.items() if len(gs) >= 2), key=lambda n: (-len(per_net[n]), n))
    stray = min(q for q in identifiable if q not in graded_pins and pin_net[q] in multi and pin_net[q] != into)
    traps["stray_pin"] = {"pin": list(stray), "into_pin": list(per_net[into][0][0]), "groups_of_that_net": len(per_net[into])}
    traps["free_clusters"] = sorted((sorted(c) for c in clusters.values() if len(c) >= 2), key=lambda c: (-len(c), c))
    (TASK / "solution" / "traps.json").write_text(json.dumps(traps, indent=1) + "\n")

    write_notes(parts, rule_failures, aliases, bw, bh)
    removed = sorted(f"{a}.{b}: {r}" for (a, b), r in reasons.items() if pin_net[(a, b)] in multi)
    report = {"scale_px_per_mm": SCALE, "image_px": [W, H], "board_mm": [round(bw, 2), round(bh, 2)],
              "copper_layers": 6, "parts": len(parts), "pins": len(pin_net), "multi_pin_nets": len(multi),
              "pins_on_multi_pin_nets": sum(len(v) for v in multi.values()),
              "graded_groups": len(groups), "blocks": block_table, "graded_pins": sum(len(g) for g in groups),
              "group_sizes": [len(g) for g in groups],
              "graded_parts": len({q[0] for g in groups for q in g}),
              "identifiable_pins_on_multi_pin_nets": sum(1 for q in identifiable if pin_net[q] in multi),
              "parts_not_numbered": rule_failures,
              "pins_not_identifiable": removed,
              "groups_split_by_pixel_proof": split_by_pixels,
              "graded_pins_proved": sum(len(g) for g in groups),
              "mark_reading": {r: [p.get("mark_how"), p.get("mark_margin_mm")] for r, p in sorted(parts.items())
                               if p.get("mark_how")},
              "vias": len(hole_shown),
              "vias_hole_shown_on_top": sum(1 for v in hole_shown.values() if "top" in v),
              "vias_hole_shown_on_bottom": sum(1 for v in hole_shown.values() if "bottom" in v),
              "aliases": aliases, "labels": {s: len(labels[s]) for s in OUTER},
              "labels_over_copper": sorted(over_copper), "labels_not_placed": sorted(unplaced), "pixel_shorts": len(shorts)}
    report["traced_by_eye"] = [{"pins": p, "path": d} for p, d in EYE_TRACE]
    report["not_followed_by_eye_removed_from_grading"] = sorted(".".join(q) for q in NOT_FOLLOWED_BY_EYE)
    report.update(extra_proofs(items, parts, groups, pin_net, hole_shown, identifiable, board))
    (HERE / "visibility-report.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k not in ("aliases", "mark_reading", "pins_not_identifiable")}))


def write_group_paths(groups, parts, pin_net, puf, pin_px, items, pieces, uf, pin_pieces, px):
    """source/group-paths.json, for tracing graded groups by eye in the final views: for each group the views its
    pixel-proved copper path touches (a via's ring counts), the views where it has tracks or pours, each pin's side and pad centre in pixels of its side's view, and whether the
    group's copper runs within 0.2 mm of a copper pour of another net."""
    comp_root = {}
    for key in list(puf.p):
        comp_root.setdefault(puf.find(key), set()).add(key[0])
    piece_root = [uf.find(k) for k in range(len(pieces))]
    pours = {}
    for it in items:
        if it["kind"] == "zone":
            for s, poly in it["polys"].items():
                pours.setdefault(s, []).append((it["net"], poly))
    out = []
    for k, g in enumerate(groups):
        root = uf.find(pin_pieces[g[0]][0])
        views = sorted(comp_root.get(puf.find(sorted(pin_px[g[0]])[0]), set()))
        mine, wired = {}, set()
        for j, (i, s, poly) in enumerate(pieces):
            if piece_root[j] == root:
                mine.setdefault(s, []).append(poly)
                if items[i]["kind"] in ("track", "zone"):
                    wired.add(s)
        near = sorted({s for s, polys in mine.items() for net, z in pours.get(s, [])
                       if net != pin_net[g[0]] and unary_union(polys).distance(z) < 0.2})
        pins = []
        for ref, num in g:
            p = parts[ref]
            c = p["pads"][num][0]["centre"]
            u, v = px(c[0], c[1], p["side"])
            pins.append({"pin": [ref, num], "side": p["side"], "px": [round(u), round(v)], "rule": p["rule"]})
        out.append({"group": k, "net": pin_net[g[0]], "views": views, "tracks_or_pours_on": sorted(wired),
                    "near_other_pour": near, "pins": pins})
    (HERE / "group-paths.json").write_text(json.dumps(out, indent=1) + "\n")


def extra_proofs(items, parts, groups, pin_net, hole_shown, identifiable, board):
    """Figures for the report on what makes this board hard, each tied to the proofs above: copper areas (pours) of
    different nets side by side on one layer and the narrowest gap between them, vias in pads, net ties, and the
    bottom parts numbered as seen from below."""
    out = {}
    pours = {}
    for it in items:
        if it["kind"] == "zone" and it["net"]:
            for s, poly in it["polys"].items():
                pours.setdefault(s, {}).setdefault(it["net"], []).append(poly)
    out["pours_by_layer"] = {s: sorted(d) for s, d in pours.items()}
    gaps = {}
    for s, d in pours.items():
        nets = sorted(d)
        u = {n: unary_union(d[n]) for n in nets}
        best = None
        for i, a in enumerate(nets):
            for b in nets[i + 1:]:
                g = u[a].distance(u[b])
                if g < 0.5 and (best is None or g < best[0]):
                    best = (round(g, 3), a, b)
        gaps[s] = best
    out["narrowest_gap_between_pours_mm"] = gaps
    all_gap = {}
    for s, _l in VIEWS:
        by_net = {}
        for it in items:
            if it["net"] and s in it["polys"]:
                by_net.setdefault(it["net"], []).append(it["polys"][s])
        u = {n: unary_union(v) for n, v in by_net.items()}
        names = sorted(u)
        tree = STRtree([u[n] for n in names])
        best = 9.0
        for i, n in enumerate(names):
            for j in tree.query(u[n].buffer(0.3)):
                if int(j) > i:
                    best = min(best, u[n].distance(u[names[int(j)]]))
        all_gap[s] = round(best, 3)
    out["narrowest_copper_gap_between_nets_mm"] = all_gap
    out["narrowest_copper_gap_between_nets_px"] = {s: round(g * SCALE, 1) for s, g in all_gap.items()}
    graded_pins = {q for g in groups for q in g}
    vip, vip_graded = 0, 0
    for i, it in enumerate(items):
        if it["kind"] != "via":
            continue
        c = it["hole"].centroid
        for pd in items:
            if pd["kind"] == "pad" and pd["net"] == it["net"] and any(poly.contains(c) for poly in pd["polys"].values()):
                vip += 1
                vip_graded += pd["pin"] in graded_pins
                break
    out["vias_in_pads"] = vip
    out["vias_in_pads_of_graded_pins"] = vip_graded
    out["net_ties"] = sorted(f.GetReference() for f in board.GetFootprints() if f.IsNetTie())
    bottom = [r for r, p in parts.items() if p["side"] == "bottom"]
    out["parts_on_bottom"] = len(bottom)
    out["bottom_parts_numbered_from_marks_seen_from_below"] = sum(
        1 for r in bottom if parts[r]["numbered"] and parts[r]["rule"] != "either")
    out["graded_pins_on_bottom_parts"] = sum(1 for q in graded_pins if parts[q[0]]["side"] == "bottom")
    sides = [{parts[q[0]]["side"] for q in g} for g in groups]
    out["graded_groups_across_both_sides"] = sum(1 for s in sides if len(s) == 2)
    return out


def render(cls, bodies, parts, body_index, outer, rng):
    """The final picture of one layer from its supersampled class map: palette colours, part bodies in their own
    colours, mask relief, averaging down to the view's pixels, a slight blur of the board (bodies and silkscreen stay
    sharp), uneven light and noise."""
    pal = PALETTE["outer" if outer else "inner"]
    lut = np.zeros((8, 3), np.float32)
    for k, c in pal.items():
        lut[k] = c
    img = lut[cls]
    if outer:
        colours = np.zeros((max(body_index.values()) + 1, 3), np.float32)
        for ref, k in body_index.items():
            pre = ref.rstrip("0123456789")
            if pre == "D" and parts[ref]["name"].startswith("LED_"):
                pre = "LED"
            colours[k] = BODY_COLOURS.get(pre, (50, 50, 54))
        body = cls == 5
        img[body] = colours[bodies[body]]
        cu = cls == 2                       # solder mask: a raised, lighter edge along the copper it covers
        img[cu & ~ndi.binary_erosion(cu, iterations=SS)] += (14, 22, 12)
    else:
        cu = cls == 2
        img[cu & ~ndi.binary_erosion(cu, iterations=SS)] -= (16, 12, 8)
    h, w = cls.shape[0] // SS, cls.shape[1] // SS
    img = img.reshape(h, SS, w, SS, 3).mean(axis=(1, 3))
    over = (cls >= 5).reshape(h, SS, w, SS).any(axis=(1, 3))
    del cls
    if outer:
        pad = np.isclose(img, pal[3]).all(-1)
        img[pad] += rng.normal(0, 6, (int(pad.sum()), 1)).astype(np.float32)
    keep = img[over].copy()
    for ch in range(3):
        img[..., ch] = ndi.gaussian_filter(img[..., ch], 0.45)
    img[over] = keep
    field = ndi.gaussian_filter(rng.normal(0, 1, (h // 16 + 1, w // 16 + 1)), 4)
    field = field / (np.abs(field).max() + 1e-9)
    field = np.kron(field, np.ones((16, 16)))[:h, :w]
    yy, xx = np.mgrid[0:h, 0:w]
    vign = 1.0 - 0.06 * (((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 2
    img *= ((1.0 + 0.035 * field) * vign)[..., None].astype(np.float32)
    img += rng.normal(0, 4.5, (h, w, 1)).astype(np.float32)
    img += rng.normal(0, 2.5, (h, w, 3)).astype(np.float32)
    return np.clip(img, 0, 255).astype(np.uint8)


def read_classes(img, outer, parts):
    """The fixed reader of the pixel proof: a 3x3 median filter, then each pixel to the nearest palette colour (body
    colours count as body, the soft rim of a pad as board; copper right beside print or a body counts as board). Returns a class map with the classes of PALETTE."""
    med = ndi.median_filter(img, size=(3, 3, 1)).astype(np.float32)
    pal = dict(PALETTE["outer" if outer else "inner"])
    keys = list(pal)
    cols = [pal[k] for k in keys]
    if outer:
        for c in set(BODY_COLOURS.values()) | {(50, 50, 54)}:
            keys.append(5)
            cols.append(c)
        # The soft rim of a pad is not copper where it meets bare board, and is copper where it meets copper.
        keys += [1, 2]
        cols += [tuple((np.array(pal[3]) + np.array(pal[1])) / 2), tuple((np.array(pal[3]) + np.array(pal[2])) / 2)]
    cols = np.array(cols, np.float32)
    best = np.zeros(img.shape[:2], np.int32)
    bestd = np.full(img.shape[:2], np.inf, np.float32)
    for i, c in enumerate(cols):
        d = ((med - c) ** 2).sum(-1)
        m = d < bestd
        best[m], bestd[m] = i, d[m]
    out = np.array(keys, np.int32)[best]
    if outer:
        # Copper seen between the strokes of print or right beside a body is not trusted.
        printed = ndi.binary_dilation(out >= 5, structure=np.ones((3, 3)))
        out[printed & (out < 5) & (out != 4)] = 1
    return out


def find_traps(items, pieces, hole_shown, groups, pin_net, parts, uf, pin_pieces):
    """Pins for the wrong-answer cases: a graded group whose shown via passes through an inner plane of another net
    without joining it (so following the via onto that plane is wrong), and two neighbouring pins of a fine-pitch
    chip on different graded groups (read swapped)."""
    group_of = {q: k for k, g in enumerate(groups) for q in g}
    root_group = {}
    for k, g in enumerate(groups):
        for q in g:
            root_group[uf.find(pin_pieces[q][0])] = k
    planes = [(it, s) for it in items if it["kind"] == "zone" for s in it["polys"] if s in INNER]
    traps = {"via_through_plane": [], "swapped_neighbours": []}
    for i, it in enumerate(items):
        if it["kind"] != "via" or not ({"top", "bottom"} & hole_shown.get(i, set())):
            continue
        ks = [k for s in it["pieces"] for k in it["pieces"][s]]
        if not ks or uf.find(ks[0]) not in root_group:
            continue
        g_own = root_group[uf.find(ks[0])]
        c = it["hole"].centroid
        for z, s in planes:
            if z["net"] == it["net"] or not z["polys"][s].buffer(0.8).contains(c):
                continue
            zk = [k for k in z["pieces"].get(s, [])]
            if not zk or uf.find(zk[0]) not in root_group:
                continue
            g_other = root_group[uf.find(zk[0])]
            traps["via_through_plane"].append({"pin": list(groups[g_own][0]), "plane_pin": list(groups[g_other][0]),
                                               "layer": s, "via_mm": [round(c.x, 2), round(c.y, 2)]})
            break
        if len(traps["via_through_plane"]) >= 6:
            break
    for ref in ("U10", "U14", "U6", "U8", "U12", "U16"):
        nums = sorted((int(q[1]), q) for q in group_of if q[0] == ref and q[1].isdigit())
        for (a, qa), (b, qb) in zip(nums, nums[1:]):
            if b == a + 1 and pin_net[qa] != pin_net[qb] and group_of[qa] != group_of[qb]:
                traps["swapped_neighbours"].append([list(qa), list(qb)])
                break
    return traps


def write_notes(parts, rule_failures, aliases, bw, bh):
    def key(r):
        pre = r.rstrip("0123456789")
        return (pre, int(r[len(pre):]) if r[len(pre):].isdigit() else 0)

    rows = []
    for r in sorted(parts, key=key):
        p = parts[r]
        value, pkg = bom_entry(p["value"], p["name"], p["fitted"])
        # The notes and the views agree on every part: a part listed as not fitted is drawn without a body, and a
        # part drawn with a body is listed as fitted.
        assert ("not fitted" in value) == (not p["fitted"]), (r, value)
        assert p["fitted"] or p["body"].is_empty, f"{r} is listed as not fitted but drawn with a body"
        rows.append(f"| {r} | {value} | {pkg} | {p['side']} |")
    not_fitted = sorted((r for r, p in parts.items() if not p["fitted"]), key=key)
    fitted_note = (
        f"Parts listed as {NOT_FITTED} ({', '.join(not_fitted)}) are not on the board: the views show their bare "
        "pads and no body. Every other part in the list is fitted and drawn with its body." if not_fitted else
        "Every part in the list is fitted and drawn with its body; a resistor whose value is \"not stated\" is fitted "
        "too, only its value is not given.") + (
        " The pads of a part that is not fitted are pins like any other: they are checked wherever shown copper "
        "joins them to other pins.")
    sheet_rows = []
    for name in SHEETS.values():
        members = sorted((r for r, p in parts.items() if p["sheet"] == name), key=key)
        if members:
            sheet_rows.append(f"| {name} | {', '.join(members)} |")
    by_rule = {}
    for r, p in parts.items():
        if r not in rule_failures:
            by_rule.setdefault(p["rule"], []).append(r)

    def names(rule, pre=None):
        rs = sorted((r for r in by_rule.get(rule, []) if pre is None or r.rstrip("0123456789") in pre), key=key)
        return ", ".join(rs)

    (TASK / "environment" / "board-notes.md").write_text(f"""# Board notes

## Views (`views/`)

The board has six copper layers and parts on both sides. Each view is one copper layer, all at one scale, 50 pixels
per millimetre, and each is titled in its top margin:

| File | Layer | Seen from | Mirrored |
|---|---|---|---|
| `top.png` | 1, top copper, with the top parts | above | no |
| `inner1.png` | 2, first inner layer (under the top) | above | no |
| `inner2.png` | 3, second inner layer | above | no |
| `inner3.png` | 4, third inner layer | above | no |
| `inner4.png` | 5, fourth inner layer (above the bottom) | above | no |
| `bottom.png` | 6, bottom copper, with the bottom parts | below | yes: left and right are swapped compared with the other five views |

The outer views are like photographs of the board: green solder mask covers the copper, so a track or a copper
area under the mask shows only as a lighter green with a raised edge; pads are bare metal; drill holes are dark.
Parts sit on the board and hide what is under them; designators and pin-1 marks are printed in white and hide the
copper under them too. {fitted_note} Each designator is nearer its own part than any other part whose designator starts with the
same letters; where there was no room for it, a designator is left out (that part's pins are not checked).

The inner views are drawings of bare copper: copper (tracks and copper areas) is orange-brown, bare laminate is
pale tan, drill holes are dark, and the page around the board is off-white. Neighbouring copper areas of different
nets are separated by thin lines of bare laminate (0.13 to 0.15 mm, 6 to 7 pixels); copper on both sides of such a line is
not joined. Every via and plated hole goes through all six layers; a via or hole joins a layer only where that
layer's copper reaches it (a hole standing in a ring of bare laminate inside a copper area is not joined to it). A
via may sit inside a pad (in the pad's copper), and then joins that pad.

## Marks

- A white dot on a part's body (or, for a part without a body, on the board beside it) is next to its pin 1.
- A white bar across a diode's or LED's body is at its pin 1.
- Two-pin resistors, capacitors and ferrite beads, the push button and mounting holes have no mark.

## Frame

Board coordinates in millimetres as seen from the top: origin at the lower-left corner of the outline, X to the
right, Y up. The outline is {bw:.2f} by {bh:.2f}.

## Parts

| Designator | Value | Package | Side |
|---|---|---|---|
{chr(10).join(rows)}

## Schematic sheets

The design's schematic is drawn on these sheets; each part is on one of them.

| Sheet | Parts |
|---|---|
{chr(10).join(sheet_rows)}

## Pin numbers

A pin is named by its designator and its number. Numbers follow from the marks, seen from the side the part is
mounted on: a top part as in `top.png`, a bottom part as in `bottom.png` (seen from below). So "anticlockwise" for a
bottom part means anticlockwise as it appears in `bottom.png`, and it is clockwise when the board is seen from the
top.

- Chips ({names("chip")}): the dot is next to pin 1, on the body. Pin 1 is the pad nearest the dot; where the dot sits in a corner
  that two pins share, pin 1 is the first met going anticlockwise round the part from the dot. The pin positions
  are then numbered anticlockwise round the part, side by side, at each side's pin pitch; a pad that covers two
  positions takes the lower number, and the next pad the number after the positions it covers. Pads under the
  middle of a body are not checked.
- Diodes and LEDs ({names("diode")}): pin 1 at the bar, the other pad pin 2.
- Connectors, solder jumpers and jumper headers ({names("row")}): pin 1 next to the dot (on the board beside the
  part when it has no body), then 2, 3, ... in order of distance from pin 1.
- Board-to-board connectors ({names("grid")}): contacts are named by a letter and a two-digit number. A01 is the
  contact next to the dot; letters A, B, C, D step across the short side of the grid away from A01, numbers 01 to
  10 along the long side away from A01 (so A10 is at the far end of A01's row).
- Two-pin resistors, capacitors, ferrite beads and the push button may be numbered either way round.
- {", ".join(sorted(rule_failures, key=key))}: their pin numbers do not follow from these rules (or there are no pins
  to number); their pins are not checked.
""")


def rim_pads(p, drop_mid):
    """(number, what shows of the pad beside the part's own body) for the pads round a part, on its side; pads under
    the middle of the body are left out when drop_mid."""
    out = []
    side = p["side"]
    for num, lst in p["pads"].items():
        for d in lst:
            poly = d["polys"].get(side) or next(iter(d["polys"].values()))
            if drop_mid and not p["body"].is_empty and \
                    Point(d["centre"]).distance(p["body"].exterior) > 0.45 and p["body"].contains(Point(d["centre"])):
                continue
            seen = poly.difference(p["body"]) if not p["body"].is_empty else poly
            out.append((num, seen if seen.area > 0.01 * poly.area else poly))
    return out


main()
