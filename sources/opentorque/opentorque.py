"""The OpenTorque actuator as data: its solids named, in the corrected solved pose (the single source of truth).

Used by ``make_tasks.py`` only (run by the task author inside a task's agent image; never by an agent or a
verifier). Reads the publisher's STEP file, checks its SHA-256, names every solid by its volume and position, and
turns each planet gear ``PHASE_DEG`` about its own axis: as published, each planet's teeth overlap the sun's and the
housing's by about 0.19 mm (six meshes); turned 2 degrees they clear both. Nothing else is changed.

Every part's axis is parallel to Z: the housing's axis is the Z axis, and each planet turns on its own axis
parallel to it, at ``ORBIT`` mm from the centre.
"""

import hashlib
import math
from pathlib import Path

import FreeCAD as App
import Part

V = App.Vector

SOURCE = {
    "url": "https://github.com/G-Levine/OpenTorque-Actuator",
    "commit": "412762e9a4ca424564d3ebed882db95ef4b22ed9",
    "file": "STEP/opentorque.step",
    "sha256": "715965dc130555453d7d76d7ab51beeb8a5566a35cc37aae25cbb81151c879a3",
    "licence": "CC BY-SA 4.0",
}
PHASE_DEG = -2.0          # each planet turned about its own axis (+Z) to clear its meshes
ORBIT = 27.0              # planet axes from the housing axis, mm
PLANET_ANGLES = {1: 90.0, 2: 210.0, 3: 330.0}   # planet k's axis direction from the centre, degrees
BALLS = 12                # balls in each planet bearing

# Kinds of solid, by volume (mm3) in the publisher's file. Left out: the backplate, the encoder cover and the encoder
# magnet holder (nothing in the model fixes their turn about the axis, and the holder touches nothing).
KINDS = {
    "housing": 157303.52, "retainer": 24470.41, "carrier_a": 59018.15, "carrier_b": 37489.33,
    "carrier_c": 20846.37, "xr_outer": 8090.25, "xr_inner": 7306.08, "xr_rollers": 1935.22, "sun": 8724.51,
    "planet": 19207.63, "pb_outer": 441.6, "pb_inner": 224.95, "ball": 7.45, "shield": 37.11, "pin": 589.05,
}
LEFT_OUT = {"backplate": 27481.81, "encoder_cover": 11602.39, "magnet_holder": 1823.78}
COUNTS = {"planet": 3, "pin": 3, "pb_outer": 3, "pb_inner": 3, "shield": 6, "ball": 3 * BALLS}
DESCRIPTION = {
    "housing": "actuator housing with the ring gear's internal teeth", "retainer": "output bearing retainer",
    "carrier_a": "planet carrier, output plate", "carrier_b": "planet carrier, middle plate",
    "carrier_c": "planet carrier, end plate", "xr_outer": "crossed-roller bearing, outer ring",
    "xr_inner": "crossed-roller bearing, inner ring", "xr_rollers": "crossed-roller bearing, rollers",
    "sun": "sun gear", "planet": "planet gear", "pb_outer": "planet bearing, outer ring",
    "pb_inner": "planet bearing, inner ring", "ball": "planet bearing, ball", "shield": "planet bearing, shield",
    "pin": "planet pin (dowel)",
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def axis_of(k):
    """(x, y) of planet k's axis."""
    a = math.radians(PLANET_ANGLES[k])
    return ORBIT * math.cos(a), ORBIT * math.sin(a)


def kind_of(volume):
    for table in (KINDS, LEFT_OUT):
        for kind, v in table.items():
            if abs(volume - v) <= 0.001 * v:
                return kind
    raise ValueError(f"no kind has volume {volume:.2f}")


def nearest_planet(c):
    return min(PLANET_ANGLES, key=lambda k: math.hypot(c.x - axis_of(k)[0], c.y - axis_of(k)[1]))


def load(path):
    """{name: solid} in the corrected solved pose, and {name: kind}. Raises if the file is not the expected one."""
    if sha256(path) != SOURCE["sha256"]:
        raise SystemExit(f"{path}: not the expected source file (SHA-256 differs)")
    solids = Part.read(str(path)).Solids
    shapes, kinds = {}, {}
    by_kind = {}
    for solid in solids:
        kind = kind_of(solid.Volume)
        if kind in LEFT_OUT:
            continue
        by_kind.setdefault(kind, []).append(solid)
    for kind, found in by_kind.items():
        if len(found) != COUNTS.get(kind, 1):
            raise SystemExit(f"{kind}: {len(found)} solids, expected {COUNTS.get(kind, 1)}")
        if kind in ("planet", "pin", "pb_outer", "pb_inner"):
            for s in found:
                shapes[f"{kind}_{nearest_planet(s.CenterOfMass)}" if kind in ("planet", "pin")
                       else f"pb{nearest_planet(s.CenterOfMass)}_{kind[3:]}"] = s
        elif kind == "shield":
            for s in found:
                k = nearest_planet(s.CenterOfMass)
                shapes[f"pb{k}_shield_{1 if s.CenterOfMass.z < 50 else 2}"] = s
        elif kind == "ball":
            for s in found:
                k = nearest_planet(s.CenterOfMass)
                x, y = axis_of(k)
                c = s.CenterOfMass
                j = int(round(((math.degrees(math.atan2(c.y - y, c.x - x)) - 90) % 360) / (360 / BALLS))) % BALLS
                shapes[f"pb{k}_ball_{j + 1:02d}"] = s
        else:
            shapes[kind] = found[0]
    for name, s in shapes.items():
        kinds[name] = kind_of(s.Volume)
    if len(shapes) != sum(COUNTS.get(k, 1) for k in KINDS):
        raise SystemExit(f"{len(shapes)} named solids; names collided")
    for k in PLANET_ANGLES:
        x, y = axis_of(k)
        shapes[f"planet_{k}"] = shapes[f"planet_{k}"].copy()
        shapes[f"planet_{k}"].rotate(V(x, y, 0), V(0, 0, 1), PHASE_DEG)
    return shapes, kinds


def spin_point(name, shape):
    """A point on the part's own axis (at its centre of mass's height)."""
    c = shape.CenterOfMass
    k = None
    if name.startswith(("planet_", "pin_")):
        k = int(name.split("_")[1])
    elif name.startswith("pb"):
        k = int(name[2])
    x, y = axis_of(k) if k else (0.0, 0.0)
    return [x, y, c.z]


def group_of(name):
    """The sub-system a part belongs to."""
    if name in ("retainer", "xr_outer", "xr_inner", "xr_rollers"):
        return "output_bearing"
    if name.startswith(("carrier_", "pin_")):
        return "carrier"
    if name.startswith("pb"):
        return f"planet_{name[2]}_bearing"
    if name.startswith("planet_"):
        return f"planet_{name[-1]}_gear"
    if name == "sun":
        return "sun_gear"
    return None
