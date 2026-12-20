"""Assemble the two lower legs from the supplied parts and save /workspace/lower_legs.FCStd.

Task note: this reference solution applies, to each supplied file, the rigid motion stored in motions.json when
the inputs were made (source/make_inputs.py); it does not search for the positions itself. How each position
follows from the geometry is set out at the top of source/make_inputs.py and checked by the cases in cases/.

The cases in cases/ run this file with FAULT set; the reference solution leaves it unset.
"""

import json
from pathlib import Path

import FreeCAD as App
import Part

V = App.Vector
PARTS = "/workspace/input/parts/"
M = json.loads((Path(__file__).resolve().parent / "motions.json").read_text())
FAULT = globals().get("FAULT")


def place(file, rows):
    shape = Part.read(PARTS + file).Solids[0]
    shape.Placement = App.Placement(App.Matrix(*rows[0], *rows[1], *rows[2], 0, 0, 0, 1)).multiply(shape.Placement)
    return shape


def axis_of(shape):
    face = max((f for f in shape.Faces if type(f.Surface).__name__ == "Cylinder"), key=lambda f: f.Area)
    return V(face.Surface.Center), V(face.Surface.Axis).normalize()


shapes = {"base_a": Part.read(PARTS + M["base_a"]).Solids[0], "leg_b": Part.read(PARTS + M["leg_b"]).Solids[0]}
for name, (file, rows) in M["parts"].items():
    shapes[name] = place(file, rows)

foot_axis = V(*M["foot_axis"])
pin_point, pin_axis = V(*M["pin_b_point"]), V(*M["pin_b_axis"])
post_mid = V(*M["post_mid"])
knee = [n for n in shapes if n.startswith("knee_screw")]

if FAULT == "knee_screws_long":         # the M3 x 16 stock screw in all four knee holes
    for n in knee:
        shapes[n] = place(*M["wrong"][f"m3x16_{n}"])
if FAULT == "joint_screws_long":        # the M2.5 x 10 stock screw in the contact-switch joint
    for n in ("joint_screw_1", "joint_screw_2"):
        shapes[n] = place(*M["wrong"][f"m25x10_{n}"])
if FAULT == "short_pin":                # the 1.5 x 8 stock pin in place of the 1.5 x 12
    shapes["switch_pin"] = place(*M["wrong"]["pin8"])
if FAULT == "decoy_included":           # an M2.5 x 10 stock screw left lying in the file
    shapes["extra"] = Part.read(PARTS + M["wrong"]["m25x10_joint_screw_1"][0]).Solids[0]
if FAULT == "locknut_reversed":         # nylon-insert end against the washer
    shapes["locknut"].rotate(shapes["locknut"].BoundBox.Center, V(1, 0, 0), 180)
if FAULT == "knee_screws_proud":        # knee screws 1 mm short of their counterbore floors
    for n in knee:                      # every knee screw points along +X, head first
        shapes[n].translate(V(-1.0, 0, 0))
if FAULT == "switch_foot_upside_down":  # pin hole facing away from the leg
    shapes["switch_foot"].rotate(V(0, 0, -160), V(1, 0, 0), 180)
if FAULT == "switch_foot_loaded":       # pushed sideways onto one boss (not centred)
    shapes["switch_foot"].translate(V(0.14, 0, 0))
if FAULT == "ankle_foot_tilted":        # the passive ankle 15 degrees off flat
    shapes["ankle_foot"].rotate(pin_point, pin_axis, 15)
if FAULT == "ankle_pin_off_centre":     # ankle pin pushed 0.5 mm to one side
    shapes["ankle_pin"].translate(pin_axis * 0.5)
if FAULT == "tube_off_arm":             # a long tube half off the end of the foot's arm
    lo, hi = M["play"]["tube_long_1"]
    shapes["tube_long_1"].translate(foot_axis * (hi + 3.0))
if FAULT == "no_post_washer":           # the washer under the locknut left out, the nut down on the leg
    w = shapes.pop("washer_2")
    d = shapes["locknut"].CenterOfMass - w.CenterOfMass
    shapes["locknut"].translate(d * (-0.5 / d.Length))
if FAULT == "swapped_spun":             # identical parts in each other's places, each spun: equally right
    for a, b in (("knee_screw_a1", "knee_screw_b2"), ("knee_screw_a2", "knee_screw_b1"),
                 ("joint_screw_1", "joint_screw_2"), ("washer_1", "washer_2")):
        shapes[a], shapes[b] = shapes[b], shapes[a]
    for k, n in enumerate(knee + ["joint_screw_1", "joint_screw_2", "post_screw", "locknut", "washer_1"]):
        c, a = axis_of(shapes[n])
        shapes[n].rotate(c, a, 37 + 53 * k)
if FAULT == "post_reversed":            # the post put in from the other side, nut turned to match: equally right
    for n in ("post_screw", "locknut", "washer_1", "washer_2"):
        shapes[n].rotate(post_mid, V(1, 0, 0), 180)
if FAULT == "tubes_rearranged":         # tube pieces in another order and elsewhere on the arms: equally right
    plays = M["play"]
    s1, s2 = plays["tube_short_1"], plays["tube_long_1"]
    # on the first arm: the long piece against the hub side, the short one at the arm's end
    shapes["tube_long_1"].translate(foot_axis * s2[0])
    shapes["tube_short_1"].translate(foot_axis * s1[1])
    for n in ("tube_long_1", "tube_short_1", "tube_long_2", "tube_short_2"):
        c, a = axis_of(shapes[n])
        shapes[n].rotate(shapes[n].CenterOfMass, foot_axis.cross(V(1, 0, 0)).normalize(), 180)
        shapes[n].rotate(c, a, 71)
    shapes["tube_short_2"].translate(foot_axis * (plays["tube_short_2"][0] * 0.5))
if FAULT == "pins_flipped":             # both pins end for end and spun: equally right
    for n in ("switch_pin", "ankle_pin"):
        c, a = axis_of(shapes[n])
        mid = shapes[n].CenterOfMass
        perp = a.cross(V(0, 0, 1) if abs(a.z) < 0.9 else V(1, 0, 0)).normalize()
        shapes[n].rotate(mid, perp, 180)
        shapes[n].rotate(mid, a, 29)
if FAULT == "feet_turned":              # each foot a half turn that keeps its seat: equally right
    shapes["switch_foot"].rotate(V(0, 0, -160), V(0, 0, 1), 180)        # about the contact-switch leg's axis
    shapes["ankle_foot"].rotate(shapes["ankle_pin"].CenterOfMass, foot_axis.cross(pin_axis), 180)   # end for end, hub on the pin

doc = App.newDocument("LowerLegs")
for name, shape in shapes.items():
    doc.addObject("Part::Feature", name).Shape = shape
doc.recompute()
doc.saveAs("/workspace/lower_legs.FCStd")
print("saved", len(shapes), "parts", FAULT or "")
