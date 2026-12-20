"""Make this task's inputs and answer key (run once by the task author; never by the agent or the verifier).

    docker run --rm -v "$PWD":/t -v <folder with the source STEP>:/src -w /t --user root <agent image> \\
        cad-run source/make_inputs.py

Source: the Open Dynamic Robot Initiative's biped, `mechanics/biped_6dof_v1/cad_files/STEP/biped_6dof_v1.STEP`
(BSD 3-Clause; commit and hash in THIRD_PARTY.md), read as data. This task takes the robot's pelvis: the body
box (front panel, both side panels, back panel), both hip-abduction drives mounted on the back panel, and on the
left (-X) side the hip-flexion structure that the left abduction drive turns, with the hip-flexion drive it
carries. Everything below the hip flexion (the legs), the body's bottom and top panels and its electronics are
left out, and with them every fastener that touches them; so are the screws that hold the drives' covers (the
covers are not in the source model, so nothing fixes how deep those screws sit). A fastener is kept only when
every part it touches is in the set and it joins at least two of them.

Each drive is the project's belt-driven actuator: motor (stator, its bearing, rotor, shaft, brass spacer and four
countersunk screws), encoder (code-wheel hub, code wheel, bearing, module and two plastic screws), first belt
stage (motor pulley, short belt, toothed-bore pulley on a shaft pulley, two bearings), second stage (long belt,
two tensioner rollers on bearings, washers and axle screws) and output (output pulley in two bearings). The two
abduction drives sit in mirror-image housings; the flexion drive sits in a different housing, on another axis.

Writes environment/input/parts/*.step (one file per kind of part under a neutral name, each turned and moved away
from its place, plus two spare parts that belong nowhere; the front panel stays where it is and defines the
frame), environment/input/parts-list.md (neutral part numbers and quantities only), the same STEP files for the
verifier, tests/verifier/assembly.json (the answer key), solution/motions.json (the reference motions, for the
reference solution and the cases) and source/report.json (what was measured: overlaps the source model itself
has, the free play of each sliding part, every other right placement found, and the checks on the spares).

Which placements are right is decided here by measuring, in the source pose:

- spin: parts that turn in service or that nothing locks about their own axis (bearings, pulleys, rotor, shaft,
  spacers, washers, screws; not the output pulley bolted to the flexion structure). Teeth that mesh are left to
  the overlap rule: the code-wheel hub's socket on the motor pulley in ``no_interference``, a toothed bore on its
  shaft pulley in the bore pulley's own check (``mesh``), so a bore clocked off its mate's teeth costs that part;
- play: parts free to slide along their axis (the stator bearing, both belts, the toothed-bore pulley, the output
  pulleys, whose hubs sit in their bearings with nothing at either end); the range is how far each slides before
  reaching into a neighbour deeper than the design does, belts also stopping at the edge of the motor or shaft
  pulley's teeth. Whether a belt is on the teeth of both its pulleys is graded on the placed parts (``rides``),
  wherever those pulleys were put, so a belt may follow its sliding pulley and a misplaced pulley costs only its
  own check;
- turns: every part that does not turn freely is turned a quarter, half and three quarters of a turn about its
  principal axes (through the centre of its fasteners), and about its own axis by each angle a bolt pattern can
  repeat at; the body panels also about each axis of the frame through the middle of their bounding box (turned
  over: their fasteners' centre lies off their mid-plane); every part that turns freely is turned end for end (see
  ``flip_search``). A turned placement counts as right when every part it touched still touches it and it reaches
  into no part deeper than the design does. The back panel turned over is one: its holes all go through and its
  pockets hold nothing of this set.

The searches are slow (hours in one container); SHARD=i/n and MERGE=n (with CACHE, a folder outside the
repository) split them over n containers.

Faults in the source model, checked here (report.json lists every overlap): none moves a part off its seat. The
overlaps are threads modelled at full size, press fits of bearings in their bores and of the output pulleys in
their bearings, and contacts of a few hundredths of a millimetre; all are allowed by pair of kinds, so a part
seated on its mating faces is never penalised for them.
"""

import json
import os
from pathlib import Path
import random
import re
import shutil
import sys

import FreeCAD as App
import Import
import Part

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
sys.path.insert(0, str(TASK / "tests" / "lib"))
import cadassembly as ca  # noqa: E402  (tooth_span: the grader's own measure)

V = App.Vector
OUT = TASK / "environment" / "input" / "parts"
COPY = TASK / "tests" / "inputs" / "input" / "parts"
SOURCE = "/src/biped_6dof_v1.STEP"
TOUCH = 0.05            # mm: two parts touch when this close
LIMIT = 0.1             # mm: placement limit
SLACK = 0.01            # mm: a turned or slid part may reach this much deeper than the design does
STEP = 0.05             # mm: slide step when measuring play
SEED = 41

DRIVES = {"hipl": "_hip_aa_left_side_bl_biped", "hipr": "_hip_aa_right_side_bl_biped",
          "flex": "_hip_fe_left_side_bl_biped"}
BODY = {"body_structure_biped_front", "body_structure_biped_left_side", "body_structure_biped_right_side",
        "body_structure_biped_back_rev_a", "bearing_25_20_4_sbn_ET25202ZVA", "bearing_25_20_4_sbn_ET25202ZVA001"}
FIXED = "body_structure_biped_front"

# Short internal names for kinds (stem, rounded volume): used for place names in the answer key only.
SHORT = [
    (r"^_hip_aa_structure_left", None, "housing_aa_left"), (r"^_hip_aa_structure_right", None, "housing_aa_right"),
    (r"^_hip_fe_structure_left", None, "flexion_structure"), (r"^bearing_25_20_4", None, "bearing_25x20"),
    (r"^bearing_32_25_4", None, "bearing_61705"), (r"^bearing_7_3_3", None, "bearing_683"),
    (r"^bearing_8_4_2", None, "bearing_mr84"), (r"^body_structure_biped_back", None, "back_panel"),
    (r"^body_structure_biped_front", None, "front_panel"),
    (r"^body_structure_biped_left", None, "side_panel_left"), (r"^body_structure_biped_right", None, "side_panel_right"),
    (r"^encoder_avago", None, "encoder_module"), (r"^encoder_codewheel_5000", None, "code_wheel"),
    (r"^encoder_codewheel_pwb_mount", None, "code_wheel_hub"), (r"^fastener_fhs_m3_16_plastic", None, "screw_plastic"),
    (r"^fastener_fhs_m", (50, 60), "screw_stator"), (r"^fastener_fhs_m", (85, 95), "screw_axle"),
    (r"^fastener_shcs_m", (100, 120), "screw_panel"), (r"^fastener_shcs_m", (200, 220), "screw_joint"),
    (r"^fastener_washer_m", None, "washer_axle"), (r"^fasteners_m3_washer", None, "washer_joint"),
    (r"^motor_antigravity_4004_brass_spacer", None, "brass_spacer"), (r"^motor_antigravity_4004_custom_shaft", None, "motor_shaft"),
    (r"^motor_antigravity_4004_rotor", None, "rotor"), (r"^motor_antigravity_4004_stator", (300, 350), "bearing_694"),
    (r"^motor_antigravity_4004_stator", (4000, 4500), "stator"), (r"^transmission_belt_tensioner_roller", None, "roller"),
    (r"^transmission_pulley_at3_t10_center", None, "pulley_shaft"), (r"^transmission_pulley_at3_t10_motor", None, "pulley_motor"),
    (r"^transmission_pulley_at3_t30_center", None, "pulley_bore"), (r"^transmission_pulley_at3_t30_output", None, "pulley_output"),
    (r"^transmission_timing_belt_at3", (450, 520), "belt_short"), (r"^transmission_timing_belt_at3", (900, 1000), "belt_long"),
]
STAGE = {"stator": "motor", "bearing_694": "motor", "rotor": "motor", "motor_shaft": "motor", "brass_spacer": "motor",
         "screw_stator": "motor", "code_wheel_hub": "encoder", "code_wheel": "encoder", "encoder_module": "encoder",
         "screw_plastic": "encoder", "pulley_motor": "stage1", "belt_short": "stage1", "pulley_bore": "stage1",
         "pulley_shaft": "stage1", "belt_long": "stage2", "roller": "stage2", "bearing_683": "stage2",
         "washer_axle": "stage2", "screw_axle": "stage2", "pulley_output": "output", "bearing_61705": "output",
         "housing_aa_left": "housing", "housing_aa_right": "housing"}
# Score: one check per sub-system, worth its weight only when complete (every part in place, its belt on the teeth
# of both pulleys, its toothed bore meshed); the part and ride checks are reported with weight 0. The choice of
# sub-systems is explained in comparison.md, "Scoring".
SUBSYSTEM_WEIGHT = {"motor": 2.0, "encoder": 2.0, "stage1": 2.0, "stage2": 2.0, "output": 1.0, "housing": 1.0,
                    "joint": 2.0, "left_wall": 0.75, "right_wall": 0.75, "back_wall": 0.25, "front_bearing": 0.25}
RIDE_STAGE = {"belt_short": "stage1", "belt_long": "stage2"}
SPIN = {"bearing_25x20", "bearing_61705", "bearing_683", "bearing_mr84", "bearing_694", "code_wheel", "code_wheel_hub",
        "screw_plastic", "screw_stator", "screw_axle", "screw_panel", "screw_joint", "washer_axle", "washer_joint",
        "brass_spacer", "motor_shaft", "rotor", "roller", "pulley_shaft", "pulley_motor", "pulley_bore", "pulley_output"}
PLAY = {"bearing_694", "belt_short", "belt_long", "pulley_bore", "pulley_output"}
FASTENER = {"screw_plastic", "screw_stator", "screw_axle", "screw_panel", "screw_joint", "washer_axle", "washer_joint"}
MATE = {"pulley_bore": "pulley_shaft", "pulley_shaft": "pulley_bore", "code_wheel_hub": "pulley_motor",
        "pulley_motor": "code_wheel_hub"}
RIDES = {"belt_short": ("pulley_motor", "pulley_bore"), "belt_long": ("pulley_shaft", "pulley_output")}
PLATES = {"back_panel", "side_panel_left", "side_panel_right"}   # body panels, square to the assembly's frame
MESH = {"pulley_bore": "pulley_shaft"}   # a toothed bore whose clocking on its mate's teeth is graded (``mesh``)


def short_of(label, volume):
    for pattern, band, name in SHORT:
        if re.match(pattern, label) and (band is None or band[0] <= volume <= band[1]):
            return name
    raise KeyError(label)


def rows(placement):
    m = placement.toMatrix()
    return [[round(v, 12) for v in (m.A11, m.A12, m.A13, m.A14)], [round(v, 12) for v in (m.A21, m.A22, m.A23, m.A24)],
            [round(v, 12) for v in (m.A31, m.A32, m.A33, m.A34)]]


def depth(a, b):
    """Mean thickness of the overlap of two solids, as the grader measures it (cadassembly.overlap_depth)."""
    if not a.BoundBox.intersect(b.BoundBox):
        return 0.0
    c = a.common(b)
    return 2.0 * c.Volume / c.Area if c.Volume > 1e-6 and c.Area > 0 else 0.0


def touches(a, b):
    box = App.BoundBox(a.BoundBox)
    box.enlarge(TOUCH + 0.01)
    return box.intersect(b.BoundBox) and a.distToShape(b)[0] <= TOUCH


def hausdorff(a, b):
    return ca.vertex_error(ca.points(a), ca.points(b))[0]


def axis_of(shape):
    """(axis, point): the part's symmetry axis: the coaxial cylinder face parallel to its most distinct inertia
    axis that passes closest to the centre of mass."""
    props = shape.PrincipalProperties
    moments = props["Moments"]
    axes = [props["FirstAxisOfInertia"], props["SecondAxisOfInertia"], props["ThirdAxisOfInertia"]]
    gaps = [min(abs(moments[i] - moments[j]) for j in range(3) if j != i) for i in range(3)]
    principal = axes[max(range(3), key=lambda i: gaps[i])]
    c = shape.CenterOfMass
    best = None
    for f in shape.Faces:
        if f.Surface.TypeId != "Part::GeomCylinder":
            continue
        a = f.Surface.Axis
        if abs(abs(a.dot(principal)) - 1) > 1e-4:
            continue
        p = f.Surface.Center
        off = (c - p) - a * (c - p).dot(a)
        if best is None or off.Length < best[0] - 1e-6 or (abs(off.Length - best[0]) < 1e-6 and f.Area > best[3]):
            best = (off.Length, a, p + a * (c - p).dot(a), f.Area)
    if best is None or best[0] > 0.05:
        return None
    a = best[1]
    return V(a.x, a.y, a.z), best[2]


# --------------------------------------------------------------------------- loading and selection

def load():
    doc = App.newDocument("Biped")
    Import.insert(SOURCE, doc.Name)
    items = []
    for o in doc.Objects:
        if o.TypeId == "Part::Feature" and len(o.Shape.Solids) == 1:
            local = o.Shape.copy()
            local.Placement = App.Placement()
            g = local.copy()
            g.Placement = o.getGlobalPlacement()
            items.append({"label": o.Label, "local": local, "global": g, "placement": o.getGlobalPlacement(),
                          "parents": [p.Label for p in o.InListRecursive]})
    return items


def select(items):
    is_fastener = lambda i: i["label"].startswith("fastener")
    core = []
    for i in items:
        i["drive"] = next((k for k, v in DRIVES.items() if v in i["parents"]), None)
        if not is_fastener(i) and (i["label"] in BODY or i["drive"]):
            core.append(i)
    names = {i["label"] for i in core}
    others = [i for i in items if not is_fastener(i) and i["label"] not in names]
    fasteners = [i for i in items if is_fastener(i)]
    near = [f for f in fasteners if any(f["global"].BoundBox.intersect(c["global"].BoundBox) for c in core)]
    for f in near:
        f["touch_core"] = [c["label"] for c in core if touches(f["global"], c["global"])]
        f["touch_other"] = [o["label"] for o in others if touches(f["global"], o["global"])]
        f["touch_fast"] = [g["label"] for g in near if g is not f and touches(f["global"], g["global"])]
    by = {f["label"]: f for f in near}
    kept, dropped, seen = [], [], set()
    for f in near:
        if f["label"] in seen:
            continue
        cluster, todo = set(), [f["label"]]
        while todo:                       # a screw and its washer go together
            x = todo.pop()
            if x not in cluster:
                cluster.add(x)
                todo += by[x]["touch_fast"]
        seen |= cluster
        core_touch = set(sum((by[x]["touch_core"] for x in cluster), []))
        other_touch = set(sum((by[x]["touch_other"] for x in cluster), []))
        good = len(core_touch) >= 2 and not other_touch
        (kept if good else dropped).extend(by[x] for x in cluster)
    return core + kept, sorted(f["label"] for f in dropped if f["touch_core"])


def assign(chosen):
    """Kind, unit and stage of every chosen part; place names."""
    for i in chosen:
        i["short"] = short_of(i["label"], i["local"].Volume)
    housing = {d: next(i for i in chosen if i["drive"] == d and i["short"].startswith(("housing", "flexion")))
               for d in DRIVES}
    for i in chosen:
        s = i["short"]
        if i["label"] == FIXED:
            i["unit"], i["stage"] = "base", "base"
        elif s in ("flexion_structure", "screw_joint", "washer_joint"):
            i["unit"], i["stage"] = "joint", "joint"
        elif s == "bearing_25x20":
            joint = touches(i["global"], housing["flex"]["global"])
            i["unit"], i["stage"] = ("joint", "joint") if joint else ("body", "body")
        elif s in ("back_panel", "side_panel_left", "side_panel_right"):
            i["unit"], i["stage"] = "body", "body"
        elif s == "screw_panel":
            to = [h for h, x in housing.items() if h != "flex" and touches(i["global"], x["global"])]
            i["unit"], i["stage"] = (to[0], "housing") if to else ("body", "body")
        elif s == "bearing_mr84":
            i["unit"] = i["drive"]
            i["stage"] = "encoder" if any(p.startswith("motor_module") for p in i["parents"]) else "stage1"
        else:
            i["unit"], i["stage"] = i["drive"], STAGE[s]
        assert i["unit"], i["label"]
    counts = {}
    for i in chosen:
        counts[(i["unit"], i["short"])] = counts.get((i["unit"], i["short"]), 0) + 1
    seen = {}
    for i in sorted(chosen, key=lambda i: (i["unit"], i["short"], tuple(round(c, 3) for c in i["global"].CenterOfMass))):
        key = (i["unit"], i["short"])
        seen[key] = seen.get(key, 0) + 1
        i["place"] = f"{i['unit']}_{i['short']}" + (f"_{seen[key]}" if counts[key] > 1 else "")
    return chosen


# --------------------------------------------------------------------------- measuring

def overlaps(chosen):
    out = {}
    for a in range(len(chosen)):
        for b in range(a + 1, len(chosen)):
            d = depth(chosen[a]["global"], chosen[b]["global"])
            if d > 0:
                out[(chosen[a]["place"], chosen[b]["place"])] = d
    return out


_G = {}


def _init(state):
    _G.update(state)


def _allowed(m, o, design_kind):
    return design_kind.get(tuple(sorted((m["short"], o["short"]))), 0.0)


def _clear(shape, m, chosen, design_kind, skip=()):
    for o in chosen:
        if o is m or o["place"] in skip:
            continue
        if depth(shape, o["global"]) > _allowed(m, o, design_kind) + SLACK:
            return False
    return True


def slide_range(index):
    """(low, high): how far part ``index`` slides along its axis, both ways, before it reaches into a neighbour
    deeper than the design does (belts also stop where they leave the teeth of the pulley that does not slide)."""
    chosen, design_kind, spins = _G["chosen"], _G["design_kind"], _G["spins"]
    m = chosen[index]
    axis, point = _G["ride_axes"].get(m["place"]) or _G["axes"][m["place"]]
    fixed_pulley = _G["fixed_pulley"].get(m["place"])
    out = []
    for sign in (-1, 1):
        s = 0.0
        while s < 3.0:
            t = s + STEP
            moved = m["global"].copy()
            moved.translate(axis * (sign * t))
            if not _clear(moved, m, chosen, design_kind):
                break
            if fixed_pulley:
                lo, hi = ca.extent(moved, axis, point)
                span = fixed_pulley
                if lo < span[0] - 1e-6 or hi > span[1] + 1e-6:
                    break
            s = t
        out.append(sign * s)
    return m["place"], out


def flip_search(m, near, principal):
    """A freely turning part end for end: ([turn], shift range or None).

    The part is turned half a turn about an axis square to its own, then turned about its own axis to wherever
    its teeth mesh with the toothed part it engages (found by the least overlap, to 0.02 degree), and moved along
    its axis: to where either end meets the original end's seat, or, for a part free to slide, to every step
    within 3 mm. A position counts when the part still touches what it touched (for a sliding part: what it
    touches at both ends of its play) and reaches into nothing deeper than the design does. For a sliding part
    the turn is about its centre of mass and the shifts at which it fits widen its play."""
    chosen, design_kind, spins = _G["chosen"], _G["design_kind"], _G["spins"]
    g = m["global"]
    a, p = spins[m["place"]]
    c = g.CenterOfMass
    perp = [x for x in principal if abs(x.dot(a)) < 0.5] or [a.cross(V(1, 0, 0)) if abs(a.x) < 0.9 else a.cross(V(0, 1, 0))]
    b = V(perp[0].x, perp[0].y, perp[0].z)
    b.normalize()
    flipped = g.copy()
    flipped.rotate(c, b, 180)
    spec = {"spin": {"axis": [a.x, a.y, a.z], "point": [p.x, p.y, p.z]}}
    if ca.part_error(spec, flipped, g, LIMIT)["ok"]:
        return []                                   # symmetric end for end: the same part
    line = App.Placement(V(), App.Rotation(b, 180), c).multVec(p)
    sliding = m["kind"] in PLAY
    if sliding:
        shifts = [k * STEP for k in range(-60, 61)]
        lo, hi = _G["plays"].get(m["place"], (0.0, 0.0))
        ends = []
        for t in (lo, hi):
            moved = g.copy()
            moved.translate(a * t)
            ends.append({o["place"] for o in near if touches(moved, o["global"])})
        must = [o for o in near if o["place"] in ends[0] & ends[1]]
    else:
        glo, ghi = ca.extent(g, a, p)
        flo, fhi = ca.extent(flipped, a, p)
        shifts = sorted({0.0, round(glo - flo, 4), round(ghi - fhi, 4)}, key=abs)
        must = near
    phi = 0.0
    mate = MATE.get(m["kind"])
    if mate:
        other = next(o for o in chosen if o["place"] == f"{m['unit']}_{mate}")["global"]

        def spun(angle):
            x = flipped.copy()
            x.rotate(line, a, angle)
            return x
        for base in [0.0] + shifts:
            probe = flipped.copy()
            probe.translate(a * base)
            if probe.BoundBox.intersect(other.BoundBox) and probe.distToShape(other)[0] == 0:
                break
        coarse = min(range(360), key=lambda d: depth(_moved(spun(d), a, base), other))
        phi = min((coarse + k * 0.02 for k in range(-50, 51)), key=lambda d: depth(_moved(spun(d), a, base), other))
    turned = flipped.copy()
    if phi:
        turned.rotate(line, a, phi)
    valid = []
    for s in shifts:
        x = _moved(turned, a, s)
        if all(touches(x, o["global"]) for o in must) and _clear(x, m, chosen, design_kind):
            valid.append(s)
            if not sliding:
                break
    if not valid:
        return []
    if sliding:
        return [((b.x, b.y, b.z), (c.x, c.y, c.z), 180, (min(valid), max(valid)))]
    s = valid[0]
    q = c + a * (s / 2.0)
    return [((b.x, b.y, b.z), (q.x, q.y, q.z), 180)]


def _moved(shape, axis, s):
    out = shape.copy()
    out.translate(axis * s)
    return out


def turn_search(index):
    """Other right placements of part ``index``: [(axis, point, angle)]."""
    chosen, design_kind, spins, neighbours = _G["chosen"], _G["design_kind"], _G["spins"], _G["neighbours"]
    m = chosen[index]
    if m["place"] == "base" or m["short"] in FASTENER:
        return m["place"], []
    g = m["global"]
    near = [o for o in chosen if o["place"] in neighbours[m["place"]]]
    props = g.PrincipalProperties
    principal = [props["FirstAxisOfInertia"], props["SecondAxisOfInertia"], props["ThirdAxisOfInertia"]]
    candidates = []
    spin = spins.get(m["place"])
    own = _G["axes"].get(m["place"])
    if spin:                      # end for end: searched on its own (teeth, re-seat, free play)
        return m["place"], flip_search(m, near, principal)
    if True:
        pivot = g.CenterOfMass
        holders = [o for o in near if o["short"] in FASTENER]
        if holders:
            pivot = V()
            for h in holders:
                pivot += h["global"].CenterOfMass
            pivot = pivot * (1.0 / len(holders))
        for b in principal:
            for angle in (90, 180, 270):
                candidates.append((V(b.x, b.y, b.z), pivot, angle))
        if own:                   # about its own axis by every angle a bolt pattern repeats at
            a, p = own
            angles = sorted({round(360.0 * k / n, 6) for n in range(2, 13) for k in range(1, n)})
            candidates += [(a, p, angle) for angle in angles]
        if m["short"] in PLATES:  # turned over about its mid-plane: its fasteners' centre lies off that plane
            box = g.BoundBox
            mid = V((box.XMin + box.XMax) / 2, (box.YMin + box.YMax) / 2, (box.ZMin + box.ZMax) / 2)
            for b in (V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)):
                for angle in (90, 180, 270):
                    candidates.append((b, mid, angle))
    found = []
    for axis, point, angle in candidates:
        alt = g.copy()
        alt.rotate(point, axis, angle)
        if hausdorff(alt, g) <= LIMIT and (alt.CenterOfMass - g.CenterOfMass).Length <= LIMIT:
            continue
        if any(not touches(alt, o["global"]) for o in near):
            continue
        if not _clear(alt, m, chosen, design_kind):
            continue
        found.append(((axis.x, axis.y, axis.z), (point.x, point.y, point.z), angle))
    # identical answers (several angles giving the same shape) are kept once
    unique = []
    for t in found:
        alt = g.copy()
        alt.rotate(V(*t[1]), V(*t[0]), t[2])
        if all(hausdorff(alt, u[1]) > LIMIT for u in unique):
            unique.append((t, alt))
    return m["place"], [t for t, _ in unique]


# --------------------------------------------------------------------------- spares

def spare_roller(roller, axis, point):
    """The roller with its running surface 0.5 mm larger in radius (an 11 mm roller for the 10 mm one)."""
    cyl = max((f for f in roller.Faces if f.Surface.TypeId == "Part::GeomCylinder"), key=lambda f: f.Surface.Radius)
    r = cyl.Surface.Radius
    lo, hi = ca.extent(cyl, axis, point)
    base = point + axis * lo
    ring = Part.makeCylinder(r + 0.5, hi - lo, base, axis).cut(Part.makeCylinder(r - 0.05, hi - lo, base, axis))
    return roller.fuse(ring).removeSplitter().Solids[0]


def spare_bearing(bearing, axis, point):
    """The small bearing 2 mm wider (its rings carried on past one face)."""
    lo, hi = ca.extent(bearing, axis, point)
    bore = min(f.Surface.Radius for f in bearing.Faces if f.Surface.TypeId == "Part::GeomCylinder")
    outer = max(f.Surface.Radius for f in bearing.Faces if f.Surface.TypeId == "Part::GeomCylinder")
    base = point + axis * (hi - 0.01)
    ring = Part.makeCylinder(outer, 2.01, base, axis).cut(Part.makeCylinder(bore, 2.01, base, axis))
    return bearing.fuse(ring).removeSplitter().Solids[0]


def spare_fits(shape, seat, axis, point, chosen, design_kind):
    """Least excess depth (beyond the design's) of a spare put at a seat, either way round and seated at
    either end: the spare must fail every one of them."""
    out = []
    lo, hi = ca.extent(seat["global"], axis, point)
    b = axis.cross(V(1, 0, 0)) if abs(axis.x) < 0.9 else axis.cross(V(0, 1, 0))
    b.normalize()
    for flipped in (False, True):
        base = shape.copy()
        if flipped:
            base.rotate(seat["global"].CenterOfMass, b, 180)
        slo, shi = ca.extent(base, axis, point)
        for s in {0.0, lo - slo, hi - shi}:
            moved = base.copy()
            moved.translate(axis * s)
            out.append(max(depth(moved, o["global"]) - _allowed(seat, o, design_kind) for o in chosen if o is not seat))
    return min(out)


# --------------------------------------------------------------------------- main

def main():
    items = load()
    chosen, dropped = select(items)
    chosen = assign(chosen)
    by_place = {i["place"]: i for i in chosen}
    print("parts", len(chosen), flush=True)

    # Kinds: identical parts share one supplied file (same short name and volume).
    kinds = {}
    for i in chosen:
        i["kind"] = i["short"] if i["label"] != FIXED else "base"
        kinds.setdefault(i["kind"], []).append(i)
    for k, members in kinds.items():
        vols = {round(m["local"].Volume, 2) for m in members}
        assert len(vols) == 1, (k, vols)

    # Overlaps the publisher's model has (threads at nominal size, press fits, small faults), by pair of kinds.
    cached = Path(os.environ.get("CACHE", "/nonexistent")) / "overlaps.json"
    if cached.is_file():
        pairs = {tuple(k.split("+")): v for k, v in json.loads(cached.read_text()).items()}
    else:
        pairs = overlaps(chosen)
        if cached.parent.is_dir():
            cached.write_text(json.dumps({"+".join(k): v for k, v in pairs.items()}))
    design_kind = {}
    for (a, b), d in pairs.items():
        key = tuple(sorted((by_place[a]["short"], by_place[b]["short"])))
        design_kind[key] = max(design_kind.get(key, 0.0), d)
    # A part pinched between two of the same kind (the output pulley between its bearings' inner rings) may seat
    # against either: its allowance with that kind is the sum of the two.
    pinched = {}
    for i in chosen:
        per = {}
        for (a, b), d in pairs.items():
            if i["place"] in (a, b):
                other = by_place[b if a == i["place"] else a]
                per.setdefault(other["short"], []).append(d)
        for other, ds in per.items():
            if len(ds) == 2 and i["short"] in PLAY and i["short"] not in ("belt_short", "belt_long"):
                key = tuple(sorted((i["short"], other)))
                pinched[key] = max(pinched.get(key, 0.0), sum(ds))
    design_kind.update(pinched)
    print("overlapping pairs", len(pairs), "pinched", pinched, flush=True)

    # Axes.
    axes, spins = {}, {}
    for i in chosen:
        if i["kind"] in SPIN or i["kind"] in PLAY or i["kind"] == "stator":
            found = axis_of(i["global"])
            if found:
                axes[i["place"]] = found
    hipl_output = by_place["hipl_pulley_output"]
    for i in chosen:
        if i["kind"] in SPIN and i["place"] != hipl_output["place"]:   # the bolted output pulley is locked
            assert i["place"] in axes, i["place"]
            spins[i["place"]] = axes[i["place"]]
    belt_axes = {}
    for i in chosen:
        if i["kind"] in ("belt_short", "belt_long"):
            cyl = max((f for f in i["global"].Faces if f.Surface.TypeId == "Part::GeomCylinder"), key=lambda f: f.Area)
            a = cyl.Surface.Axis
            belt_axes[i["place"]] = (V(a.x, a.y, a.z), i["global"].CenterOfMass)

    # Which pulleys each belt wraps: the two of the right kinds in its drive.
    rides, fixed_pulley, ride_axes = [], {}, {}
    for i in chosen:
        if i["kind"] in RIDES:
            on = [by_place[f"{i['unit']}_{k}"] for k in RIDES[i["kind"]]]
            a, p = spins[on[0]["place"]]
            rides.append({"belt": i, "pulleys": on, "axis": a, "point": p})
            span = ca.tooth_span(on[0]["global"], a, p)
            bspan = ca.extent(i["global"], a, p)
            fixed_pulley[i["place"]] = span
            ride_axes[i["place"]] = (a, p)
            for q in on:
                qs = ca.tooth_span(q["global"], a, p)
                assert qs and qs[0] - 1e-3 <= bspan[0] and bspan[1] <= qs[1] + 1e-3, (i["place"], q["place"], qs, bspan)
    print("rides ok in the source", flush=True)

    cached = Path(os.environ.get("CACHE", "/nonexistent")) / "neighbours.json"
    if cached.is_file():
        neighbours = json.loads(cached.read_text())
    else:
        neighbours = {}
        for i in chosen:
            neighbours[i["place"]] = [o["place"] for o in chosen if o is not i and touches(i["global"], o["global"])]
        if cached.parent.is_dir():
            cached.write_text(json.dumps(neighbours))
    state = {"chosen": chosen, "design_kind": design_kind, "spins": spins, "axes": axes, "neighbours": neighbours,
             "belt_axes": belt_axes, "fixed_pulley": fixed_pulley,
             "ride_axes": ride_axes}
    _init(state)
    # The searches are slow; the author may split them over several containers (SHARD=i/n, each writing its
    # share to CACHE) and then run once more with MERGE=n to read them back.
    cache = Path(os.environ.get("CACHE", "/tmp"))
    play_jobs = [n for n, i in enumerate(chosen) if i["kind"] in PLAY]
    turn_jobs = list(range(len(chosen)))
    only = set(filter(None, os.environ.get("ONLY", "").split(",")))
    if only:
        turn_jobs = [j for j in turn_jobs if chosen[j]["kind"] in only]
        play_jobs = []
    if os.environ.get("SHARD"):
        k, n = map(int, os.environ["SHARD"].split("/"))
        known = {}
        for path in sorted(cache.glob("shard_*.json")):
            known.update(json.loads(path.read_text())["plays"])
        _G["plays"] = known if len(known) == len(play_jobs) or only else dict(slide_range(j) for j in play_jobs)
        part = {"plays": dict(slide_range(j) for j in play_jobs if j % n == k),
                "turns": dict(turn_search(j) for j in turn_jobs if j % n == k)}
        (cache / f"{'extra' if only else 'shard'}_{k}.json").write_text(json.dumps(part))
        print("shard", k, "done")
        return
    if os.environ.get("MERGE"):
        plays, turns = {}, {}
        for prefix in ("shard", "extra"):         # later searches of some kinds replace the first
            for k in range(int(os.environ["MERGE"])):
                path = cache / f"{prefix}_{k}.json"
                if path.is_file():
                    part = json.loads(path.read_text())
                    plays.update(part["plays"])
                    turns.update({p: [tuple(map(tuple, t[:2])) + tuple(t[2:]) for t in v] for p, v in part["turns"].items()})
    else:
        plays = dict(slide_range(j) for j in play_jobs)
        _G["plays"] = plays
        turns = dict(turn_search(j) for j in turn_jobs)
    for place, found in turns.items():     # a sliding part turned end for end widens its play
        for t in found:
            if len(t) > 3:
                lo, hi = plays[place]
                plays[place] = [min(lo, t[3][0]), max(hi, t[3][1])]
    print("play", plays, flush=True)
    turns = {k: v for k, v in turns.items() if v}
    print("turns", {k: len(v) for k, v in turns.items()}, flush=True)

    # Spares: built from parts of the set, each must fail at every seat of the part it imitates.
    roller = kinds["roller"][0]
    bearing = kinds["bearing_mr84"][0]
    spares = {"roller": spare_roller(roller["global"], *spins[roller["place"]]),
              "bearing_mr84": spare_bearing(bearing["global"], *spins[bearing["place"]])}
    spare_report = {}
    for k, shape in spares.items():
        assert abs(shape.Volume - kinds[k][0]["global"].Volume) > 0.01 * kinds[k][0]["global"].Volume
        worst = []
        for seat in kinds[k]:
            # the spare at this seat (seats differ by a rigid motion from the first copy)
            motion = seat["placement"].multiply(kinds[k][0]["placement"].inverse())
            moved = shape.copy()
            moved.transformShape(motion.toMatrix(), True)
            excess = spare_fits(moved, seat, *spins[seat["place"]], chosen, design_kind)
            worst.append(round(excess, 4))
            assert excess > 2 * LIMIT + 0.02, (k, seat["place"], excess)
        spare_report[k] = {"volume": round(shape.Volume, 3), "least_excess_depth_at_each_seat_mm": worst}
    print("spares", spare_report, flush=True)

    # Supplied files: one per kind, neutral names in a seeded order, each turned and moved away.
    rng = random.Random(SEED)
    names = sorted(k for k in kinds if k != "base")
    files = names + [f"spare_{k}" for k in spares]
    rng.shuffle(files)
    numbers = list(range(1, len(files) + 1))
    file_of = {k: f"part_{n:03d}.step" for k, n in zip(files, numbers)}
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.rmtree(COPY, ignore_errors=True)
    OUT.mkdir(parents=True)
    COPY.mkdir(parents=True)
    kinds["base"][0]["global"].exportStep(str(OUT / "base.step"))
    supplied_pl = {}
    for n, k in enumerate(files):
        local = spares[k[6:]].copy() if k.startswith("spare_") else kinds[k][0]["local"].copy()
        if k.startswith("spare_"):
            first = kinds[k[6:]][0]
            local.transformShape(first["placement"].inverse().toMatrix(), True)
        centre = local.CenterOfMass
        axis = V(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
        axis.normalize()
        pl = App.Placement(V(150 + 70 * (n % 7), -150 + 70 * (n // 7), 300), App.Rotation(axis, rng.uniform(25, 335))).multiply(
            App.Placement(-centre, App.Rotation()))
        supplied_pl[k] = pl
        shape = local.copy()
        shape.transformShape(pl.toMatrix(), True)
        shape.exportStep(str(OUT / file_of[k]))
    for f in OUT.iterdir():
        shutil.copy(f, COPY / f.name)

    # Part numbers: neutral, in another seeded order; the list gives quantities only.
    part_numbers = sorted(names, key=lambda k: rng.random())
    number_of = {k: f"P-{4101 + n}" for n, k in enumerate(part_numbers)}

    # The answer key.
    def v3(v):
        return [round(v.x, 9), round(v.y, 9), round(v.z, 9)]

    def subsystem(i):
        if i["unit"] != "body":
            return i["stage"]
        if i["short"] in ("side_panel_left", "side_panel_right"):
            return i["short"].split("_")[-1] + "_wall"
        if i["short"] == "screw_panel":
            return next(n for n in neighbours[i["place"]] if n.startswith("body_side_panel_")).split("_")[-1] + "_wall"
        return {"back_panel": "back_wall", "bearing_25x20": "front_bearing"}[i["short"]]

    stage_members = {}
    for i in chosen:
        if i["kind"] != "base":
            stage_members.setdefault((i["unit"], subsystem(i)), []).append(i)
    spec_parts = [{"name": "base", "file": "base.step", "fixed": True}]
    motions = {}
    for i in sorted(chosen, key=lambda i: i["place"]):
        if i["kind"] == "base":
            continue
        motion = i["placement"].multiply(supplied_pl[i["kind"]].inverse())
        entry = {"name": i["place"], "file": file_of[i["kind"]], "placement": rows(motion), "weight": 0.0}
        if i["place"] in spins:
            a, p = spins[i["place"]]
            entry["spin"] = {"axis": v3(a), "point": v3(p)}
        if i["place"] in plays:
            a = (ride_axes.get(i["place"]) or axes[i["place"]])[0]
            lo, hi = plays[i["place"]]
            if hi - lo > 0:
                entry["play"] = {"axis": v3(a), "min": round(lo, 4), "max": round(hi, 4)}
        if i["kind"] in MESH:
            entry["mesh"] = f"{i['unit']}_{MESH[i['kind']]}"
        if i["place"] in turns:
            entry["turns"] = [{"axis": [round(c, 12) for c in t[0]], "point": [round(c, 9) for c in t[1]], "angle": t[2]}
                              for t in turns[i["place"]]]
        spec_parts.append(entry)
        motions[i["place"]] = {"file": file_of[i["kind"]], "rows": rows(motion), "unit": i["unit"], "stage": i["stage"],
                               "kind": i["kind"], "spin": entry.get("spin"), "play": entry.get("play"),
                               "turns": entry.get("turns"),
                               "flip_play": next((list(t[3]) for t in turns.get(i["place"], []) if len(t) > 3), None),
                               "axis": v3(axes[i["place"]][0]) if i["place"] in axes else None,
                               "axis_point": v3(axes[i["place"]][1]) if i["place"] in axes else None}
    swap = []
    for k in names:
        if len(kinds[k]) > 1:
            swap.append(sorted(m["place"] for m in kinds[k]))
    ride_names = {(r["belt"]["unit"], RIDE_STAGE[r["belt"]["kind"]]): f"{r['belt']['place']}_on_teeth" for r in rides}
    groups = {}
    for (u, s), members in sorted(stage_members.items()):
        group = {"parts": sorted(m["place"] for m in members)}
        if (u, s) in ride_names:
            group["rides"] = [ride_names[(u, s)]]
        group["weight"] = SUBSYSTEM_WEIGHT[s]
        groups[u if u == s else f"{u}_{s}"] = group
    allow = {}
    for (a, b), d in sorted(design_kind.items()):
        allow[f"{a}+{b}"] = round(d + 0.005, 4)
    spec = {"version": 1, "output": "pelvis.FCStd", "parts_dir": "input/parts", "precision_mm": 0.1, "limit_mm": LIMIT,
            "volume_rel": 0.002, "parts": spec_parts, "swap": swap, "groups": groups,
            "rides": [{"name": f"{r['belt']['place']}_on_teeth", "belt": r["belt"]["place"],
                       "pulleys": [q["place"] for q in r["pulleys"]], "axis": v3(r["axis"]), "point": v3(r["point"]),
                       "weight": 0.0} for r in sorted(rides, key=lambda r: r["belt"]["place"])],
            "interference_depth_mm": 2 * LIMIT, "interference_depth_allow": allow,
            "identified_weight": 1.0, "interference_weight": 2.0}
    # interference allowances are by kind name; the grader's _kind strips only a trailing number, so give
    # allowances by place name for every pair of places whose kinds have one.
    place_allow = {}
    for a in chosen:
        for b in chosen:
            if a["place"] < b["place"]:
                key = tuple(sorted((a["short"], b["short"])))
                if key in design_kind:
                    pa = "base" if a["kind"] == "base" else a["place"]
                    pb = "base" if b["kind"] == "base" else b["place"]
                    place_allow[f"{pa}+{pb}"] = round(design_kind[key] + 0.005, 4)
    spec["interference_depth_allow"] = dict(sorted(place_allow.items()))
    ca.check_spec(spec)
    (TASK / "tests" / "verifier" / "assembly.json").write_text(json.dumps(spec, indent=1) + "\n")

    # Pose: the point midway between the flexion drive's two output bearings, on the flexion axis.
    b1, b2 = (by_place[f"flex_bearing_61705_{n}"]["global"].CenterOfMass for n in (1, 2))
    pose = (b1 + b2) * 0.5
    (TASK / "solution" / "motions.json").write_text(json.dumps(
        {"parts": motions, "pose_point": v3(pose),
         "abduction_axis": {"axis": v3(spins["hipl_bearing_61705_1"][0]), "point": v3(spins["hipl_bearing_61705_1"][1])},
         "rides": spec["rides"],
         "spares": {k: {"file": file_of[f"spare_{k}"], "seat": kinds[k][0]["place"],
                        "rows": rows(kinds[k][0]["placement"].multiply(supplied_pl[f"spare_{k}"].inverse()))}
                    for k in spares}}, indent=0) + "\n")

    lines = [f"| {number_of[k]} | {len(kinds[k])} |" for k in sorted(names, key=lambda k: number_of[k])]
    (TASK / "environment" / "input" / "parts-list.md").write_text(
        "# Parts list\n\nEvery part of the assembly except the base (base.step, already in place), by part number.\n\n"
        "| Part number | Quantity |\n|---|---|\n" + "\n".join(lines) + "\n")

    report = {"parts": len(chosen), "kinds": len(kinds), "supplied_files": len(files) + 1,
              "fasteners_dropped": dropped,
              "source_overlap_depths_mm": {f"{a}+{b}": round(d, 4) for (a, b), d in sorted(pairs.items())},
              "pinched_allowances_mm": {"+".join(k): round(v, 4) for k, v in pinched.items()},
              "play_mm": plays, "other_right_placements": {k: [[list(map(lambda c: round(c, 6), t[0])),
                                                                 list(map(lambda c: round(c, 6), t[1])), t[2]] for t in v]
                                                           for k, v in sorted(turns.items())},
              "spares": spare_report, "pose_point": v3(pose),
              "files": {file_of[k]: (k if k.startswith("spare_") else number_of[k]) for k in files},
              "kinds_by_number": {number_of[k]: [k, len(kinds[k])] for k in names}}
    (HERE / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    print("parts", len(chosen), "kinds", len(kinds), "pose", v3(pose))


main()
