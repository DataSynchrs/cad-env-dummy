"""Alternative: the right-hand housing built directly in its own coordinates (no mirror operation), the bore,
groove, chamfer, through bore and pilot as one revolved profile, pockets from extruded rounded-rectangle sketches,
and the result kept as a document tree of Part::Cut / Part::MultiFuse features. Must pass."""

import math

import FreeCAD as App
import Part

V = App.Vector
doc = App.newDocument("HousingRH")


def feat(name, shape):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    return obj


def rounded_rect(x0, y0, x1, y1, r, z):
    """Closed wire of a rectangle with corner radius r in the plane Z = z."""
    def arc(cx, cy, a0):
        pts = [V(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)), z) for a in (a0, a0 + 45, a0 + 90)]
        return Part.Arc(*pts).toShape()
    e = [Part.makeLine(V(x0 + r, y0, z), V(x1 - r, y0, z)), arc(x1 - r, y0 + r, -90),
         Part.makeLine(V(x1, y0 + r, z), V(x1, y1 - r, z)), arc(x1 - r, y1 - r, 0),
         Part.makeLine(V(x1 - r, y1, z), V(x0 + r, y1, z)), arc(x0 + r, y1 - r, 90),
         Part.makeLine(V(x0, y1 - r, z), V(x0, y0 + r, z)), arc(x0 + r, y0 + r, 180)]
    return Part.Wire(e)


def prism(x0, y0, x1, y1, r, z0, z1):
    return Part.Face(rounded_rect(x0, y0, x1, y1, r, z0)).extrude(V(0, 0, z1 - z0))


# Right-hand frame: the left-hand drawing's X values change sign.
block = feat("Block", prism(-70, -36, 40, 36, 6, 0, 26))
boss = feat("Boss", Part.makeCylinder(32, 13, V(0, 0, 25)))
body = doc.addObject("Part::MultiFuse", "Body")
body.Shapes = [block, boss]

a = math.radians(30)
wedge = Part.Face(Part.makePolygon([V(-58, -50, 26), V(-58 - 40 * math.cos(a), -50, 26 - 40 * math.sin(a)),
                                    V(-98, -50, 66), V(-58, -50, 66), V(-58, -50, 26)])).extrude(V(0, 100, 0))

rb, rp = 47.0125 / 2, 42.0195 / 2
profile = [(0, -1), (rp, -1), (rp, 4), (15, 4), (15, 24), (rb, 24), (rb, 34.15), (24.75, 34.15), (24.75, 36),
           (rb, 36), (rb, 37.2), (rb + 0.8, 38), (rb + 0.8, 39), (0, 39)]
pts = [V(r, 0, z) for r, z in profile]
bore = Part.Face(Part.makePolygon(pts + [pts[0]])).revolve(V(0, 0, 0), V(0, 0, 1), 360)

tools = [wedge, bore]
for k in range(8):
    t = math.radians(22.5 + 45 * k)
    tools.append(Part.makeCylinder(1.25, 7, V(28 * math.cos(t), 28 * math.sin(t), 32)))
for k in range(4):
    t = math.radians(45 + 90 * k)
    tools.append(Part.makeCylinder(1.25, 9, V(26 * math.cos(t), 26 * math.sin(t), -1)))
for x, y in ((30, 26), (30, -26), (-60, 26), (-60, -26)):
    tools += [Part.makeCylinder(2.75, 40, V(x, y, -1)), Part.makeCylinder(5, 6.5, V(x, y, -1))]
for x, y in ((30, 0), (-64, -12)):
    tools.append(Part.makeCylinder(2.003, 9, V(x, y, -1)))
pocket = prism(-56, -15, -36, 15, 3, -1, 7).cut(Part.makeCylinder(5, 7, V(-46, 0, 1.5)))
tools += [pocket, Part.makeCylinder(1.25, 5.5, V(-46, 0, 1)), Part.makeCylinder(3, 16, V(-55, 0, 3.5), V(-1, 0, 0))]
tools += [prism(-54, 2, -36, 24, 3, 20, 27), prism(-54, -24, -36, -2, 3, 20, 27)]
for x in (22, -8, -36):
    tools.append(Part.makeCylinder(1.25, 7, V(x, 37, 13), V(0, -1, 0)))
tools.append(Part.makeBox(8, 4, 28, V(-14, -37, -1)))
n = V(-math.sin(a), 0, math.cos(a))
down = V(-math.cos(a), 0, -math.sin(a))
for y in (16, -16):
    p = V(-58, y, 26) + down * 6
    tools.append(Part.makeCylinder(1.65, 9, p + n * 1, n * -1))
cutter = feat("Cuts", tools[0].multiFuse(tools[1:]))
result = doc.addObject("Part::Cut", "AH30R")
result.Base, result.Tool = body, cutter
for obj in (block, boss, body, cutter):
    obj.Visibility = False
doc.recompute()
assert result.Shape.isValid(), "invalid"
print("volume", round(result.Shape.Volume, 3), len(result.Shape.Solids))
doc.saveAs("/workspace/housing_rh.FCStd")
