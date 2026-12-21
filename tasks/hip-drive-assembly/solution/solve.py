"""Assemble the biped's pelvis from the supplied parts and save /workspace/pelvis.FCStd.

Task note: this reference solution applies, to each supplied file, the rigid motion that the task author
measured from the publisher's own assembly (solution/motions.json); it does not identify the parts or search for
their positions itself. That every position follows from the parts' geometry and the stated pose, which other
placements are equally right, and that the spare parts fit no seat, is worked out in source/make_inputs.py and
checked by the wrong and alternative cases in cases/.

The cases in cases/ run this file with FAULT set (and SEED for the perturbed case); the reference solution
leaves it unset.
"""

import json
import random

import FreeCAD as App
import Part

V = App.Vector
PARTS = "/workspace/input/parts/"
DATA = json.load(open("/solution/motions.json"))
MOTIONS = DATA["parts"]
FAULT = globals().get("FAULT")
SEED = globals().get("SEED", 1)
_files = {}


def read(file):
    if file not in _files:
        _files[file] = Part.read(PARTS + file).Solids[0]
    return _files[file].copy()


def place(file, rows):
    shape = read(file)
    shape.Placement = App.Placement(App.Matrix(*rows[0], *rows[1], *rows[2], 0, 0, 0, 1)).multiply(shape.Placement)
    return shape


shapes = {"base": read("base.step")}
for name, m in MOTIONS.items():
    shapes[name] = place(m["file"], m["rows"])


def named(unit=None, kind=None, stage=None):
    return sorted(n for n, m in MOTIONS.items() if (unit is None or m["unit"] == unit)
                  and (kind is None or m["kind"] == kind) and (stage is None or m["stage"] == stage))


def turn(name, axis, point, angle):
    shapes[name].rotate(V(*point), V(*axis), angle)


def slide(name, amount):
    axis = MOTIONS[name]["play"]["axis"] if MOTIONS[name].get("play") else MOTIONS[name]["axis"]
    shapes[name].translate(V(*axis) * amount)


def flip(name):
    """End for end about an axis square to the part's own axis, through its centre of mass."""
    a = V(*MOTIONS[name]["axis"])
    b = a.cross(V(1, 0, 0)) if abs(a.x) < 0.9 else a.cross(V(0, 1, 0))
    shapes[name].rotate(shapes[name].CenterOfMass, b, 180)


def mesh(name, mate):
    """Turn a freely turning part about its own axis to where its teeth mesh with ``mate``'s (least overlap)."""
    a = V(*MOTIONS[name]["spin"]["axis"])
    c = shapes[name].CenterOfMass

    def overlap(angle):
        x = shapes[name].copy()
        x.rotate(c, a, angle)
        common = x.common(shapes[mate])
        return common.Volume

    best = min(range(0, 360, 1), key=overlap)
    best = min((best + k * 0.02 for k in range(-50, 51)), key=overlap)
    shapes[name].rotate(c, a, best)


def outward(name, centre):
    """The part's own axis, pointing away from ``centre``."""
    a = V(*MOTIONS[name]["axis"])
    return a if (shapes[name].CenterOfMass - centre).dot(a) > 0 else a * -1


rng = random.Random(SEED)

# ---- wrong answers (each must fail, and fail the checks of the trap it sets)
if FAULT == "rotor_reversed":            # left abduction drive: rotor end for end, its bell into the stator
    flip("hipl_rotor")
if FAULT == "encoder_turned":            # right abduction drive: encoder module the other way its two holes fit
    screws = named("hipr", "screw_plastic")
    mid = (shapes[screws[0]].CenterOfMass + shapes[screws[1]].CenterOfMass) * 0.5
    turn("hipr_encoder_module", MOTIONS["hipr_motor_shaft"]["axis"], mid, 180)
if FAULT == "rollers_reversed":          # flexion drive: both tensioner rollers end for end, lips off their bearings
    for n in named("flex", "roller"):
        flip(n)
if FAULT == "short_belt_off_teeth":      # toothed-bore pulley and short belt each inside its own range, moved
    best = None                          # apart as far as their ranges allow (the drive where that is furthest)
    for unit in ("hipl", "hipr", "flex"):
        bore, belt = MOTIONS[f"{unit}_pulley_bore"]["play"], MOTIONS[f"{unit}_belt_short"]["play"]
        along = V(*bore["axis"]).dot(V(*belt["axis"]))
        for p in (bore["min"], bore["max"]):
            for b in (belt["min"], belt["max"]):
                apart = abs(b - p * along)
                if best is None or apart > best[0]:
                    best = (apart, unit, p, b, bore, belt)
    _, unit, p, b, bore, belt = best
    shapes[f"{unit}_pulley_bore"].translate(V(*bore["axis"]) * p)
    shapes[f"{unit}_belt_short"].translate(V(*belt["axis"]) * b)
if FAULT == "pose_off":                  # the flexion structure and all it carries 15 degrees off the stated pose
    ab = DATA["abduction_axis"]
    for n in named("joint") + named("flex") + ["hipl_pulley_output"]:
        if n == "joint_bearing_25x20":
            continue
        turn(n, ab["axis"], ab["point"], 15)
if FAULT == "output_clocked":            # left abduction output pulley turned on its axis: bolt holes off the bolts
    m = MOTIONS["hipl_pulley_output"]
    turn("hipl_pulley_output", m["axis"], m["axis_point"], 20)
if FAULT == "stator_screws_out":         # one repeated mistake: all twelve stator screws 1 mm out, in all drives
    for n in named(kind="screw_stator"):
        stator = shapes[n.split("_")[0] + "_stator"].CenterOfMass
        shapes[n].translate(outward(n, stator) * 1.0)
if FAULT == "panel_screw_out":           # one small part: one screw holding the right housing 1 mm out of its seat
    n = "hipr_screw_panel_1"
    shapes[n].translate(outward(n, shapes["body_back_panel"].CenterOfMass) * 1.0)
if FAULT == "bore_clocked":              # flexion drive: toothed-bore pulley 15 degrees off its shaft pulley's teeth
    m = MOTIONS["flex_pulley_bore"]["spin"]
    turn("flex_pulley_bore", m["axis"], m["point"], 15)
if FAULT in ("pulley_shifted", "belt_left_off"):   # left abduction drive: motor pulley 0.2 mm along its shaft,
    m = MOTIONS["hipl_pulley_motor"]["spin"]       # the short belt following it or slid the other way
    shapes["hipl_pulley_motor"].translate(V(*m["axis"]) * 0.2)
    belt = MOTIONS["hipl_belt_short"]["play"]
    along = V(*belt["axis"]).dot(V(*m["axis"]))
    away = belt["min"] if along > 0 else belt["max"]
    shapes["hipl_belt_short"].translate(V(*belt["axis"]) * (0.2 * along if FAULT == "pulley_shifted" else away))
if FAULT == "spare_roller":              # flexion drive: the larger spare roller in place of a roller
    spare = DATA["spares"]["roller"]
    shapes["flex_roller_1"] = place(spare["file"], spare["rows"])
    first = MOTIONS[spare["seat"]]
    seat = MOTIONS["flex_roller_1"]
    # carry the spare from the seat it was made at to this roller's seat
    motion = (App.Placement(App.Matrix(*seat["rows"][0], *seat["rows"][1], *seat["rows"][2], 0, 0, 0, 1))
              .multiply(App.Placement(App.Matrix(*first["rows"][0], *first["rows"][1], *first["rows"][2], 0, 0, 0, 1)).inverse()))
    shapes["flex_roller_1"].Placement = motion.multiply(shapes["flex_roller_1"].Placement)

if FAULT == "ring_wrong_side":           # right abduction drive: the motor shaft's hub ring on the far side of the
    r = DATA["rings"]["hipr_ring_hub_2"]  # code-wheel hub (between hub and motor pulley), hub and code wheel moved
    d = V(*r["toward"])                   # back onto the end bearing: its rim and skirt reach into the hub's socket
    for n in ("hipr_code_wheel_hub", "hipr_code_wheel"):
        shapes[n].translate(d * -r["thickness"])
    shapes["hipr_ring_hub_2"].translate(d * (r["pulley_face"] - r["thickness"]))
if FAULT == "rings_exchanged":           # the two abduction drives' thin motor-shaft rings in each other's places
    a, b = DATA["rings"]["hipl_ring_hub_1"], DATA["rings"]["hipr_ring_hub_2"]   # (both shafts point the same way)
    shapes["hipl_ring_hub_1"].translate(V(*b["base"]) - V(*a["base"]))
    shapes["hipr_ring_hub_2"].translate(V(*a["base"]) - V(*b["base"]))
if FAULT == "spare_ring":                # flexion drive: the spare ring in place of the motor shaft's thin ring
    spare = DATA["spares"]["ring_hub_3"]
    shapes["flex_ring_hub_3"] = place(spare["file"], spare["rows"])

# ---- other right answers (each must score 1)
if FAULT == "respun":                    # every freely turning part at another angle about its axis; parts on
    lines = []                           # one axis turn together, so that meshing teeth stay meshed
    for n, m in sorted(MOTIONS.items()):
        if not m.get("spin"):
            continue
        a, p = V(*m["spin"]["axis"]), V(*m["spin"]["point"])
        for line in lines:
            q = p - line["p"]
            if abs(abs(a.dot(line["a"])) - 1) < 1e-6 and (q - line["a"] * q.dot(line["a"])).Length < 0.05:
                break
        else:
            line = {"a": a, "p": p, "angle": rng.uniform(5, 355)}
            lines.append(line)
        turn(n, line["a"], line["p"], line["angle"])
if FAULT == "swapped":                   # identical parts in each other's places (across drives too)
    kinds = {}
    for n, m in MOTIONS.items():
        kinds.setdefault(m["kind"], []).append(n)
    for members in kinds.values():
        if len(members) > 1:
            moved = [shapes[n] for n in members]
            for n, s in zip(members, moved[1:] + moved[:1]):
                shapes[n] = s
if FAULT and FAULT.startswith("turned"):  # every part that may sit another way, turned that way
    k = int(FAULT.split(":")[1])
    for n, m in MOTIONS.items():
        if m.get("turns"):
            t = m["turns"][k % len(m["turns"])]
            turn(n, t["axis"], t["point"], t["angle"])
            if m.get("flip_play"):       # a sliding part turned end for end fits only further along its axis
                slide(n, sum(m["flip_play"]) / 2)
    for unit in ("hipl", "hipr", "flex"):  # the toothed bore turned to mesh again with its (turned) shaft pulley
        mesh(f"{unit}_pulley_bore", f"{unit}_pulley_shaft")
if FAULT == "back_turned":               # the back panel turned over about its mid-plane
    t = MOTIONS["body_back_panel"]["turns"][0]
    turn("body_back_panel", t["axis"], t["point"], t["angle"])
if FAULT == "slid":                      # sliding parts moved within their play, belts kept on their teeth
    for n, m in MOTIONS.items():
        if m["kind"] in ("bearing_694", "pulley_output") and m.get("play"):
            slide(n, m["play"]["min"] if m["kind"] == "bearing_694" else m["play"]["max"])
    for ride in DATA["rides"]:
        belt, bore = ride["belt"], ride["pulleys"][1]
        if MOTIONS[bore]["kind"] != "pulley_bore":
            continue
        pb, pp = MOTIONS[belt]["play"], MOTIONS[bore]["play"]
        sign = 1 if V(*pb["axis"]).dot(V(*pp["axis"])) > 0 else -1
        s = 0.9 * min(pb["max"], sign * pp["max"] if sign > 0 else -pp["min"])
        slide(belt, s)
        slide(bore, sign * s)
    for n, m in MOTIONS.items():         # long belts halfway to the end of their play away from the moved bores
        if m["kind"] == "belt_long":
            slide(n, m["play"]["max"] / 2)
if FAULT and FAULT.startswith("stack_order"):   # in each drive, another order its shaft stacks may take (the
    k = int(FAULT.split(":")[1])                 # parts between moved along the shaft), from the answer key
    for unit, options in DATA["stack_options"].items():
        if options:
            for n, v in options[k % len(options)].items():
                shapes[n].translate(V(*v))
if FAULT == "rings_flipped":             # every plain spacer ring end for end (the same places; the skirted
    for n, r in DATA["rings"].items():   # rings fit only one way round)
        if r["site"] == "pocket":
            flip(n)
if FAULT == "perturbed":                 # every part moved and turned by a little, well within the limit
    for n in MOTIONS:
        d = V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
        d.normalize()
        a = V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
        a.normalize()
        shapes[n].translate(d * 0.04)
        shapes[n].rotate(shapes[n].CenterOfMass, a, 0.01)

doc = App.newDocument("Pelvis")
for name, shape in shapes.items():
    doc.addObject("Part::Feature", name).Shape = shape
doc.recompute()
doc.saveAs("/workspace/pelvis.FCStd")
print("saved", len(shapes), "parts", FAULT or "")
