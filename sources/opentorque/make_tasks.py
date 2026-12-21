"""Make the OpenTorque task folders: three families from one model, generated from the parameters in ``TASKS``.

Run by the task author only, inside any task's agent image (FreeCAD 1.1.3), with the publisher's STEP file in a
folder of its own mounted read-only at /src (see ``opentorque.SOURCE`` for where it comes from):

    docker build -t ot-author tasks/hip-drive-assembly/environment
    docker run --rm --network none --user root -v "$PWD":/repo -v <folder with opentorque.step>:/src:ro \\
        -w /repo ot-author cad-run sources/opentorque/make_tasks.py analyse 0/12     # one per CPU, 0/12 .. 11/12
    docker run ... cad-run sources/opentorque/make_tasks.py merge
    docker run ... cad-run sources/opentorque/make_tasks.py build [task ...]

``analyse`` measures, for every part in the corrected solved pose (``opentorque.load``): how far it can slide along
its axis each way before it overlaps another part, and for every planet, how far it can turn about its own axis
each way before its teeth meet the housing's or the sun's. ``merge`` writes those to ``analysis.json``. ``build``
writes each task folder from the solved pose, the analysis and the task's parameters, and then grades its own
reference answer and its own input with the task's grader, asserting that the reference scores 1, that each fault
breaks exactly its own sub-system, that every harmless difference passes, and that every fault is seen in the
geometry (an overlap of the faulty part with another).

The solved pose is the single source of truth: every task's supplied files, answer key, reference solution and
cases are made from it. No third-party solid is reshaped; parts are only moved.
"""

import json
import math
import os
from pathlib import Path
import random
import shutil
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import opentorque as ot  # noqa: E402

V = App.Vector
SRC = Path(os.environ.get("OPENTORQUE_STEP", "/src/opentorque.step"))
TEMPLATE = ROOT / "tasks" / "hip-drive-assembly"          # Dockerfiles, cad-run and the shared grader library
FAULTFIND = ROOT / "tasks" / "hip-drive-fault-finding" / "tests" / "lib" / "faultfind.py"
ANALYSIS = HERE / "analysis.json"
LIMIT = 0.05                    # placement limit, mm
OVERLAP = 0.01                  # mm3: two parts overlap when their common volume is above this
PLAY_KINDS = {"pin", "planet", "shield", "pb_outer", "ball"}   # nothing holds these along their axis
# The sun gear sits on the motor's shaft, which is not modelled, so nothing in the model sets its height; the
# instructions state it (SUN_Z). Left free, its clear range along the axis is not one interval (its teeth and the
# planets' meet again at some heights), so it gets no play.
SUN_Z = 35.0
SPIN_KINDS = {"sun", "planet", "pin", "pb_outer", "pb_inner", "shield", "ball", "xr_outer", "xr_inner", "xr_rollers"}
FLIP_KINDS = {"pin", "pb_outer", "pb_inner", "shield", "xr_outer", "xr_inner", "xr_rollers"}   # same either way up
TOOTH_DEG = 360.0 / 27          # one planet tooth
SUN_TOOTH_DEG = 360.0 / 9       # one sun tooth
OUTPUT = "actuator.FCStd"

# ----------------------------------------------------------------------------------------------- the task table
# family "assembly": place the parts listed in "place" (all others are given in place in fixed.FCStd).
# family "faults":   the whole unit as built, with "faults" (each breaks one sub-system) and "harmless" differences.
# family "phasing":  the whole unit as built with gears turned off their mesh ("turn", degrees about each gear's own
#                    axis); "play_deg" is the backlash each planet must keep each way.
# Fault and harmless operations: misphase (spin a gear "deg"), flip (end for end about its centre, square to its
# axis), turn (declared equally-right turn number "turn"), spin_set (turn a bearing's balls together "deg" about the
# bearing axis), slide (along the axis, "frac" of the way to the end of the part's play), spin (turn "deg" about its
# own axis; for a planet, whole teeth keep it meshed).
ALL = None
TASKS = {
    "opentorque-assembly": {
        "family": "assembly", "seed": 101, "place": ALL, "timeout": 3600,
        "summary": "the whole actuator"},
    "opentorque-gear-stage-assembly": {
        "family": "assembly", "seed": 102, "place": ["sun", "planet_1", "planet_2", "planet_3"], "timeout": 1800,
        "summary": "the gear stage (sun and planets) into the actuator, the rest given in place"},
    "opentorque-bearing-assembly": {
        "family": "assembly", "seed": 103, "timeout": 2700,
        "place": ["xr_outer", "xr_inner", "xr_rollers", "pin_1", "pin_2", "pin_3"]
                 + [f"pb{k}_{p}" for k in (1, 2, 3) for p in ("outer", "inner", "shield_1", "shield_2")]
                 + [f"pb{k}_ball_{j:02d}" for k in (1, 2, 3) for j in range(1, 13)],
        "summary": "the bearings (the crossed-roller output bearing, the three planet bearings ball by ball) and the "
                   "planet pins, the rest given in place"},
    "opentorque-fault-finding-gears": {
        "family": "faults", "seed": 201, "timeout": 3600,
        "faults": [
            {"id": "planet_misphased", "op": "misphase", "parts": ["planet_2"], "deg": 6.0,
             "says": "a planet turned 6 degrees on its axis: its teeth run into the sun's and the ring's"},
            {"id": "sun_reversed", "op": "flip", "parts": ["sun"],
             "says": "sun gear end for end: its flange runs into the planets"},
            {"id": "retainer_reversed", "op": "flip", "parts": ["retainer"],
             "says": "bearing retainer end for end: it runs into the crossed-roller bearing's outer ring"},
            {"id": "ball_off_raceway", "op": "radial", "parts": ["pb1_ball_05"], "mm": -0.3,
             "says": "a planet bearing ball 0.3 mm in from its raceway, into the inner ring"}],
        "harmless": [
            {"id": "output_plate_turned", "op": "turn", "parts": ["carrier_a"], "turn": 0,
             "says": "carrier output plate a third of a turn round: every hole that joins a part of the set lines up"},
            {"id": "balls_moved", "op": "spin_set", "bearing": 3, "deg": 11.0,
             "says": "a planet bearing's balls moved round their raceway (no cage is modelled)"}]},
    "opentorque-fault-finding-carrier": {
        "family": "faults", "seed": 202, "timeout": 3600,
        "faults": [
            {"id": "end_plate_reversed", "op": "flip", "parts": ["carrier_c"],
             "says": "carrier end plate end for end: it runs into the middle plate, the planets and the pins"},
            {"id": "retainer_reversed", "op": "flip", "parts": ["retainer"],
             "says": "bearing retainer end for end: it runs into the crossed-roller bearing's outer ring"},
            {"id": "shield_pushed_in", "op": "shift", "parts": ["pb2_shield_2"], "mm": -0.3,
             "says": "a planet bearing's shield pushed 0.3 mm into the bearing, into its balls"},
            {"id": "planet_misphased", "op": "misphase", "parts": ["planet_1"], "deg": 4.0,
             "says": "a planet turned 4 degrees on its axis: its teeth run into the sun's and the ring's"}],
        "harmless": [
            {"id": "shield_out", "op": "slide", "parts": ["pb1_shield_2"], "frac": 0.6,
             "says": "a planet bearing's shield slid along its axis within its free play"},
            {"id": "planet_slid", "op": "slide", "parts": ["planet_2"], "frac": 0.8,
             "says": "a planet gear slid along its axis within its free play"},
            {"id": "planet_two_teeth", "op": "spin", "parts": ["planet_3"], "deg": 2 * TOOTH_DEG,
             "says": "a planet turned two whole teeth on its axis: still in mesh"}]},
    "opentorque-fault-finding-mixed": {
        "family": "faults", "seed": 203, "timeout": 3600,
        "faults": [
            {"id": "middle_plate_reversed", "op": "flip", "parts": ["carrier_b"],
             "says": "carrier middle plate end for end: it runs into the end plate, the planets and their bearings"},
            {"id": "planet_misphased", "op": "misphase", "parts": ["planet_1"], "deg": -5.0,
             "says": "a planet turned 5 degrees on its axis: its teeth run into the sun's and the ring's"},
            {"id": "sun_reversed", "op": "flip", "parts": ["sun"],
             "says": "sun gear end for end: its flange runs into the planets"},
            {"id": "ball_off_raceway", "op": "radial", "parts": ["pb3_ball_09"], "mm": 0.3,
             "says": "a planet bearing ball 0.3 mm out from its raceway, into the outer ring"}],
        "harmless": [
            {"id": "balls_moved", "op": "spin_set", "bearing": 2, "deg": -9.0,
             "says": "a planet bearing's balls moved round their raceway (no cage is modelled)"},
            {"id": "planet_two_teeth", "op": "spin", "parts": ["planet_2"], "deg": -2 * TOOTH_DEG,
             "says": "a planet turned two whole teeth on its axis: still in mesh"},
            {"id": "retainer_turned", "op": "turn", "parts": ["retainer"], "turn": 2,
             "says": "bearing retainer turned by its bolt pattern"}]},
    "opentorque-gear-phasing-planets": {
        "family": "phasing", "seed": 301, "timeout": 1800, "play_deg": 0.2,
        "turn": {"planet_1": 7.5, "planet_2": -4.0, "planet_3": 2.5}},
    "opentorque-gear-phasing-sun": {
        "family": "phasing", "seed": 302, "timeout": 1800, "play_deg": 0.2,
        "turn": {"sun": 17.0, "planet_2": 6.0}},
    "opentorque-gear-phasing-tight": {
        "family": "phasing", "seed": 303, "timeout": 1800, "play_deg": "tight",
        "turn": {"sun": -11.0, "planet_1": -3.0, "planet_2": 5.0, "planet_3": 9.0}},
}


# ----------------------------------------------------------------------------------------------- geometry helpers


def rows(placement):
    m = placement.toMatrix()
    return [[round(x, 12) for x in r] for r in ([m.A11, m.A12, m.A13, m.A14], [m.A21, m.A22, m.A23, m.A24],
                                                [m.A31, m.A32, m.A33, m.A34])]


def matrix(r):
    return App.Placement(App.Matrix(*r[0], *r[1], *r[2], 0, 0, 0, 1))


def common(a, b):
    if not a.BoundBox.intersect(b.BoundBox):
        return 0.0
    return a.common(b).Volume


def overlaps(shapes, name, shape, skip=()):
    """{other part: common volume} for every part that ``shape`` (standing for ``name``) overlaps."""
    out = {}
    for n, s in shapes.items():
        if n == name or n in skip:
            continue
        v = common(shape, s)
        if v > OVERLAP:
            out[n] = round(v, 3)
    return out


def hausdorff(a, b):
    import numpy
    p = numpy.array([[v.X, v.Y, v.Z] for v in a.Vertexes])
    q = numpy.array([[v.X, v.Y, v.Z] for v in b.Vertexes])
    if len(p) != len(q):
        return math.inf
    d = ((p[:, None, :] - q[None, :, :]) ** 2).sum(axis=2)
    return math.sqrt(max(d.min(axis=1).max(), d.min(axis=0).max()))


def spun(shape, point, deg):
    out = shape.copy()
    out.rotate(V(*point), V(0, 0, 1), deg)
    return out


def flipped(shape, point):
    """End for end: half a turn about the X direction through the part's axis at its centre of mass's height."""
    out = shape.copy()
    out.rotate(V(point[0], point[1], shape.CenterOfMass.z), V(1, 0, 0), 180)
    return out


def instance_motion(first, other, p1, p2, ball=False):
    """The rigid motion taking ``first`` onto ``other`` (identical parts on parallel Z axes through p1 and p2):
    a turn about Z through p1, then a move from p1 to p2."""
    if ball:                                     # a sphere: from centre to centre
        c1, c2 = first.CenterOfMass, other.CenterOfMass
        move = App.Placement(c2 - c1, App.Rotation())
        if (first.transformed(move.toMatrix()).CenterOfMass - c2).Length > 1e-6:
            raise SystemExit("ball copies do not match")
        return move
    move = App.Placement(V(p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]), App.Rotation())
    def placed(deg):
        return move.multiply(App.Placement(V(), App.Rotation(V(0, 0, 1), deg), V(*p1)))
    def err(deg):
        return hausdorff(first.transformed(placed(deg).toMatrix()), other)
    best = min((k * 0.5 for k in range(720)), key=err)
    lo, hi = best - 0.5, best + 0.5
    for _ in range(40):                          # golden-section refinement
        a, b = lo + 0.382 * (hi - lo), lo + 0.618 * (hi - lo)
        if err(a) < err(b):
            hi = b
        else:
            lo = a
    deg = (lo + hi) / 2
    if err(deg) > 1e-4:
        raise SystemExit(f"no rigid motion maps one copy onto another ({err(deg):.2e} mm)")
    return placed(deg)


def random_motion(rng):
    q = [rng.gauss(0, 1) for _ in range(4)]
    n = math.sqrt(sum(x * x for x in q))
    rot = App.Rotation(*[x / n for x in q])
    return App.Placement(V(rng.uniform(-120, 120), rng.uniform(-120, 120), rng.uniform(-120, 120)), rot)


# ----------------------------------------------------------------------------------------------- analysis


def edge(shapes, name, sign):
    """How far ``name`` slides along +Z (sign 1) or -Z before it overlaps another part (0 to 3 mm, 0.005 mm)."""
    def hits(d):
        s = shapes[name].copy()
        s.translate(V(0, 0, sign * d))
        return bool(overlaps(shapes, name, s))
    if hits(0.01):
        return 0.0
    lo, hi = 0.0, 3.0
    if not hits(hi):
        return hi
    while hi - lo > 0.005:
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if hits(mid) else (mid, hi)
    return round(lo, 3)


def window(shapes, name, mate, point):
    """(low, high): the turns of ``name`` about its own axis, from the solved pose, that keep it clear of ``mate``
    (to 0.005 degrees), searched within half a tooth each way."""
    pitch = TOOTH_DEG if name.startswith("planet") else SUN_TOOTH_DEG
    def clear(deg):
        return common(spun(shapes[name], point, deg), shapes[mate]) <= OVERLAP
    assert clear(0.0), (name, mate)
    out = []
    for sign in (-1, 1):
        lo, hi = 0.0, 0.0
        step = 0.05
        while clear(sign * (hi + step)) and hi < pitch / 2:
            hi += step
        lo, hi = hi, hi + step
        while hi - lo > 0.005:
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if clear(sign * mid) else (lo, mid)
        out.append(round(sign * lo, 4))
    return out


def analyse(shard):
    i, n = map(int, shard.split("/"))
    shapes, kinds = ot.load(SRC)
    jobs = [("play", name) for name in sorted(shapes) if kinds[name] in PLAY_KINDS]
    jobs += [("window", f"planet_{k}", mate) for k in (1, 2, 3) for mate in ("housing", "sun")]
    jobs += [("window", "sun", f"planet_{k}") for k in (1, 2, 3)]
    jobs += [("flip", name) for name in ("sun", "planet_1", "carrier_a", "carrier_b", "carrier_c", "retainer")]
    out = {}
    for k, job in enumerate(jobs):
        if k % n != i:
            continue
        name = job[1]
        point = ot.spin_point(name, shapes[name])
        if job[0] == "play":
            out[f"play:{name}"] = [-edge(shapes, name, -1), edge(shapes, name, 1)]
        elif job[0] == "window":
            out[f"window:{name}:{job[2]}"] = window(shapes, name, job[2], point)
        else:
            s = flipped(shapes[name], point)
            s.translate(V(0, 0, shapes[name].BoundBox.ZMin - s.BoundBox.ZMin))
            out[f"flip:{name}"] = overlaps(shapes, name, s)
        print(job, out[list(out)[-1]], flush=True)
    (HERE / f"analysis-{i}.json").write_text(json.dumps(out, indent=1, sort_keys=True))


def merge():
    out = {}
    for path in sorted(HERE.glob("analysis-*.json")):
        out.update(json.loads(path.read_text()))
        path.unlink()
    shapes, _ = ot.load(SRC)
    # Design overlaps in the solved pose (none are expected: the planets were turned to clear their meshes).
    names = sorted(shapes)
    design = {f"{a}+{b}": round(common(shapes[a], shapes[b]), 4) for x, a in enumerate(names) for b in names[x + 1:]
              if common(shapes[a], shapes[b]) > 1e-6}
    out["design_overlaps"] = design
    # Is each kind that turns the same either way up? (the vertex signature about its axis, mirrored)
    import numpy
    sym = {}
    for kind in ("planet", "sun"):
        name = "planet_1" if kind == "planet" else "sun"
        s = shapes[name]
        p = ot.spin_point(name, s)
        sig = sorted((round(v.Z - s.CenterOfMass.z, 3), round(math.hypot(v.X - p[0], v.Y - p[1]), 3)) for v in s.Vertexes)
        mirrored = sorted((-h, r) for h, r in sig)
        sym[kind] = sig == mirrored
    out["flip_symmetric"] = sym
    ANALYSIS.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(json.dumps(out, indent=1, sort_keys=True))


# ----------------------------------------------------------------------------------------------- the solved model


class Model:
    """The solved pose with every part's freedoms, built once per run."""

    def __init__(self):
        self.shapes, self.kinds = ot.load(SRC)
        self.a = json.loads(ANALYSIS.read_text())
        self.names = sorted(self.shapes)
        assert abs(self.shapes["sun"].BoundBox.ZMin - SUN_Z) < 1e-6, self.shapes["sun"].BoundBox.ZMin
        self.first = {}
        for name in self.names:            # the first copy of each kind: the one its supplied file is made from
            self.first.setdefault(self.kinds[name], name)
        self.point = {n: ot.spin_point(n, self.shapes[n]) for n in self.names}
        self.instance = {}
        for name in self.names:
            first = self.first[self.kinds[name]]
            self.instance[name] = (App.Placement() if name == first else
                                   instance_motion(self.shapes[first], self.shapes[name], self.point[first],
                                                   self.point[name], ball=self.kinds[name] == "ball"))

        # A planet turned over overlaps nothing but the sun's and the ring's teeth (analysis "flip:planet_1"), so it is
        # equally right once turned on its axis to clear them: that turn, for the alternative-answer cases.
        assert set(self.a["flip:planet_1"]) <= {"housing", "sun"}, self.a["flip:planet_1"]
        if "flip_spin:planet_1" not in self.a:
            s, p = self.shapes["planet_1"], self.point["planet_1"]
            f = flipped(s, p)
            def clear(deg):
                g = spun(f, p, deg)
                return common(g, self.shapes["housing"]) <= OVERLAP and common(g, self.shapes["sun"]) <= OVERLAP
            steps = [k * 0.2 for k in range(int(TOOTH_DEG / 0.2) + 1)]
            ok = [clear(a) for a in steps]
            runs, start = [], None
            for a, good in zip(steps + [None], ok + [False]):
                if good and start is None:
                    start = a
                if not good and start is not None:
                    runs.append((start, prev))
                    start = None
                prev = a
            assert runs, "a planet turned over clears its teeth at no turn"
            lo, hi = max(runs, key=lambda r: r[1] - r[0])
            self.a["flip_spin:planet_1"] = round((lo + hi) / 2, 3)
            ANALYSIS.write_text(json.dumps(self.a, indent=1, sort_keys=True) + "\n")
        self.planet_flip_spin = self.a["flip_spin:planet_1"]

    def play(self, name):
        p = self.a.get(f"play:{name}")
        if not p or p[1] - p[0] < 0.02:
            return None
        return {"axis": [0.0, 0.0, 1.0], "min": p[0], "max": p[1]}

    def window(self, name):
        """(low, high) turn of a planet about its axis that keeps it clear of both the housing and the sun."""
        a, b = self.a[f"window:{name}:housing"], self.a[f"window:{name}:sun"]
        return max(a[0], b[0]), min(a[1], b[1])

    def entry(self, name):
        """The answer-key entry of a placed part, without its placement."""
        kind, point = self.kinds[name], self.point[name]
        e = {"name": name}
        if kind in SPIN_KINDS:
            if kind == "ball":
                k = int(name[2])
                x, y = ot.axis_of(k)
                e["ball"] = True
                e["spin"] = {"axis": [0.0, 0.0, 1.0], "point": [x, y, self.shapes[name].CenterOfMass.z]}
            else:
                e["spin"] = {"axis": [0.0, 0.0, 1.0], "point": point}
        turns = []
        if kind in FLIP_KINDS or kind == "planet":
            turns.append({"axis": [1.0, 0.0, 0.0], "point": [point[0], point[1], self.shapes[name].CenterOfMass.z],
                          "angle": 180})
        if kind == "retainer":
            turns += [{"axis": [0.0, 0.0, 1.0], "point": [0.0, 0.0, 0.0], "angle": 45 * k} for k in range(1, 8)]
        if kind.startswith("carrier"):
            turns += [{"axis": [0.0, 0.0, 1.0], "point": [0.0, 0.0, 0.0], "angle": a} for a in (120, 240)]
        if turns:
            e["turns"] = turns
        if kind in PLAY_KINDS and self.play(name):
            e["play"] = self.play(name)
        return e


# ----------------------------------------------------------------------------------------------- writing a task


def numbers_for(rng):
    """{kind: part number}, shuffled."""
    kinds = sorted(ot.KINDS)
    nums = rng.sample(range(5101, 5199), len(kinds))
    return {k: f"P-{n}" for k, n in zip(kinds, nums)}


def labels_for(model, numbers, rng):
    by_kind = {}
    for name in model.names:
        by_kind.setdefault(model.kinds[name], []).append(name)
    out = {"housing": "BASE"}
    for kind, names in by_kind.items():
        if kind == "housing":
            continue
        names = sorted(names)
        rng.shuffle(names)
        for k, name in enumerate(names, 1):
            out[name] = f"{numbers[kind]}-{k:02d}"
    return out


def export(shape, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    shape.exportStep(str(path))
    # STEP headers carry the time of export and the writer's file name; keep them fixed so a rebuild is stable
    import re
    text = path.read_text(errors="replace")
    head, sep, body = text.partition("ENDSEC;")
    head = re.sub(r"FILE_NAME\(.*?\);", "FILE_NAME('part','2026-01-01T00:00:00',(''),(''),'','','');", head,
                  count=1, flags=re.S)
    path.write_text(head + sep + body)


def write_document(shapes, labels, order, path, name="Actuator"):
    doc = App.newDocument(name)
    for prop in ("CreatedBy", "Comment", "Company", "License", "LicenseURL"):
        setattr(doc, prop, "")
    for n in order:
        obj = doc.addObject("Part::Feature", labels[n].replace("-", "_"))
        obj.Label = labels[n]
        obj.Shape = shapes[n]
    doc.recompute()
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveAs(str(path))
    App.closeDocument(doc.Name)


def grade(task, spec_path, shapes_or_doc):
    """The assembly grader's checks on a document path or a {name: shape} dict: ({check: pass}, checks)."""
    os.environ["CAD_TESTS"] = str(task / "tests")
    sys.path.insert(0, str(task / "tests" / "lib"))
    import importlib
    import cadassembly as ca
    import cadcheck as cc
    importlib.reload(cc)
    importlib.reload(ca)
    spec = ca.load_spec(spec_path)
    ctx = cc.Context()
    if isinstance(shapes_or_doc, dict):
        shapes = list(shapes_or_doc.values())
    else:
        doc = cc.open_document(shapes_or_doc)
        shapes = cc.visible_shapes(doc)
    ca.grade_shapes(ctx, spec, shapes, ca.supplied_parts(ctx, spec))
    sys.path.remove(str(task / "tests" / "lib"))
    return {n: c["pass"] for n, c in ctx.checks.items()}, ctx.checks


def copy_common(task, family):
    """Dockerfiles, cad-run, the grader library and the licence: the same in every task folder."""
    for sub in ("environment/Dockerfile", "environment/cad-run", "environment/cad_run.py", "tests/Dockerfile"):
        (task / sub).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(TEMPLATE / sub, task / sub)
    for lib in ("cad_run.py", "cadassembly.py", "cadcheck.py", "finish_grade.py"):
        (task / "tests" / "lib").mkdir(parents=True, exist_ok=True)
        shutil.copy(TEMPLATE / "tests" / "lib" / lib, task / "tests" / "lib" / lib)
    if family != "assembly":
        shutil.copy(FAULTFIND, task / "tests" / "lib" / "faultfind.py")
    shutil.copy(HERE / "LICENSE-OpenTorque.txt", task / "LICENSE-OpenTorque.txt")
    (task / "NOTICE.md").write_text(NOTICE)


NOTICE = f"""# Third-party material in this task

The 3D model data in this folder (the STEP parts, the FreeCAD documents made from them, and the placements in
the answer key and the reference solution) is adapted from the **OpenTorque Actuator** by G-Levine,
<{ot.SOURCE['url']}> (commit `{ot.SOURCE['commit']}`, file `{ot.SOURCE['file']}`, SHA-256
`{ot.SOURCE['sha256']}`), licensed under the Creative Commons Attribution-ShareAlike 4.0 International
licence (CC BY-SA 4.0). The full licence text is in `LICENSE-OpenTorque.txt`.

Changes: the solids were re-posed, not reshaped. Each of the three planet gears is turned 2 degrees about its own
axis (in the published file their teeth overlap the sun's and the housing's by about 0.19 mm); the backplate,
encoder cover and encoder magnet holder are left out; the parts are moved, renamed with neutral part numbers and,
depending on the task, turned, moved or placed wrongly on purpose as the instruction describes.

This adapted model data, and the task text that describes it (`instruction.md`, `environment/input/parts-list.md`),
are released under CC BY-SA 4.0 in turn. The grading and solution code in `tests/` and `solution/` and the
scripts in `cases/` are not adapted from the model and keep the repository's licence (`LICENSE` at its root).
"""

RULES = [
    "it sits within 0.05 mm of its assembled position. A part that turns in service (the gears, the bearing rings, "
    "rollers, shields and balls, the pins) may be at any angle about its own axis; identical parts may take each "
    "other's places; where the geometry lets a part sit in more than one way (turned, or end for end), any of them "
    "is right;",
    "parts that fit into one another share one axis: a pin in its holes, a bearing ring on its pin or in its bore, a "
    "planet gear on its bearing, the carrier in the crossed-roller bearing. Parts that bolt together (the three "
    "carrier plates to one another; the retainer to the housing) sit face to face with their bolt holes on common "
    "axes (no screws are modelled);",
    "a part that nothing holds along its axis (a pin between the bottoms of its two blind holes, a planet gear, a "
    "planet bearing's outer ring, balls and shields) may sit anywhere along it where it overlaps no other part, and a "
    "ball anywhere round its raceway;",
    "no two parts overlap, and meshing teeth do not overlap.",
]


def rules(indent=""):
    return "\n".join(f"{indent}- {r}" for r in RULES)


ACTUATOR = (
    "The actuator is a single-stage planetary gearbox. The housing's internal teeth are the ring gear. "
    "The sun gear in the middle drives three planet gears; each planet turns on a ball bearing (outer "
    "ring, inner ring, twelve balls and two shields; no cage is modelled) on a pin. The pins are held by "
    "the planet carrier: an end plate, a middle plate and an output plate, bolted together. The carrier "
    "turns in a crossed-roller bearing (outer ring, inner ring and a ring of rollers), held in the "
    "housing by a retainer. The housing's axis is the assembly's Z axis (millimetres). The sun gear sits "
    "on the motor's shaft, which is not modelled: the sun's lower face is at Z = 35 mm."
)


def toml(task, name, description, keywords, family, timeout, artifacts, extra=""):
    return f'''schema_version = "1.3"
# Declared outputs: the only files copied from the agent's container to the separate verifier container.
artifacts = {json.dumps(artifacts)}

[task]
name = "datasynchrs/{name}"
description = "{description}"
keywords = {json.dumps(keywords)}

[metadata]
family = "{family}"
{extra}# Budget for one calibration run with a coding agent (see README, "Run a task with a coding agent").
max_budget_usd = 15
max_turns = 500

[agent]
timeout_sec = {float(timeout)}
user = "cad"

[environment]
network_mode = "no-network"
build_timeout_sec = 1800.0
cpus = 2
memory_mb = 4096
storage_mb = 10240

[verifier]
environment_mode = "separate"
timeout_sec = 2700.0
user = "root"

[verifier.environment]
network_mode = "no-network"
build_timeout_sec = 1800.0
cpus = 2
memory_mb = 4096
storage_mb = 10240
'''


def test_sh(artifacts, report):
    names = [Path(a).name for a in artifacts]
    main = names[0]
    note = ("# The corrected assembly must be a regular, non-empty FCStd; otherwise the score is 0. A missing or\n"
            "# unreadable faults.json only loses the report's share (tests/lib/faultfind.py).\n" if report else
            "# The declared output must be a regular, non-empty FCStd; otherwise the score is 0.\n")
    return f'''#!/usr/bin/env bash
# Verifier entry point. Harbor runs it in the separate, offline verifier container after copying the declared
# outputs into /workspace. Writes /logs/verifier/reward.txt (the 0-1 score) and /logs/verifier/grade.json (every
# check with its weight, measured and expected values).
set -uo pipefail

mkdir -p /logs/verifier
find /logs/verifier -mindepth 1 -delete
export CAD_TESTS=/tests CAD_GRADE_PATH=/tmp/cad-grade.json CAD_PYTHONPATH=/tests/lib PYTHONPATH=/tests/lib
export CAD_OUTPUTS='["{main}"]'
rm -f "$CAD_GRADE_PATH"

{note}python3 /tests/lib/finish_grade.py --result "$CAD_GRADE_PATH" --reward score --check-outputs {main}
case $? in
  0) ;;
  2) exit 0 ;;
  *) echo "output check failed to run" >&2; exit 1 ;;
esac

HOME=$(mktemp -d) timeout --kill-after=10 2580 env CAD_SCRIPT=/tests/verifier/grade.py \\
  freecadcmd /tests/lib/cad_run.py > /logs/verifier/verifier.log 2>&1
status=$?
exec python3 /tests/lib/finish_grade.py --result "$CAD_GRADE_PATH" --reward score --exit-code "$status"
'''


GRADE_FAULTS = '''"""Grade the corrected actuator with the assembly grader, then score the repairs{report} (faultfind)."""

import json

import cadassembly as ca
import cadcheck as cc
import faultfind as ff


def grade(ctx):
    spec = ca.load_spec(ctx.reference(ca.SPEC_NAME))
    key = json.loads(ctx.reference("fault-key.json").read_text())
    doc = cc.open_document(ctx.output(spec["output"]))
    ca.grade_shapes(ctx, spec, cc.visible_shapes(doc), ca.supplied_parts(ctx, spec))
    passed = {{}}
    for name, check in ctx.checks.items():   # the assembly checks are reported; the score comes from faultfind
        if not check["required"]:
            passed[name] = check["pass"]
            check["weight"] = 0.0
    entries, problem = {read}
    ff.record(ctx, key, ff.score(key, passed, entries), problem)


cc.main(grade)
'''


def case_file(path, doc, init, expect=None):
    body = f'"""{doc}"""\n\nimport runpy\n\n'
    if expect is not None:
        body += f"EXPECT_SCORE = {expect:g}\n\n"
    body += f'runpy.run_path("/solution/solve.py", init_globals={init!r})\n'
    path.write_text(body)


class Task:
    def __init__(self, model, name, params):
        self.m, self.name, self.p = model, name, params
        self.dir = ROOT / "tasks" / name
        self.rng = random.Random(params["seed"])
        self.family = params["family"]
        place = params.get("place", ALL)
        self.placed = [n for n in model.names if n != "housing" and (place is ALL or n in place)]
        self.fixed = [n for n in model.names if n not in self.placed]
        self.numbers = numbers_for(self.rng)
        self.labels = labels_for(model, self.numbers, self.rng)
        self.report = {"task": name, "parameters": params}

    # -- files
    def supplied(self):
        """Each placed kind's file (its first copy moved away), and each part's placement from that file."""
        m = self.m
        kinds = sorted({m.kinds[n] for n in self.placed})
        files = [f"part_{k + 1:02d}.step" for k in range(len(kinds))]
        self.rng.shuffle(files)
        self.file_of, self.motion_of, self.rows = {}, {}, {}
        for kind, file in zip(kinds, files):
            self.file_of[kind] = file
            self.motion_of[kind] = random_motion(self.rng)
        for n in self.placed:
            kind = m.kinds[n]
            self.rows[n] = rows(m.instance[n].multiply(self.motion_of[kind].inverse()))

    def file_shape(self, kind):
        m = self.m
        return m.shapes[m.first[kind]].transformed(self.motion_of[kind].toMatrix())

    def placed_shape(self, n, rows_=None):
        s = self.file_shape(self.m.kinds[n]).copy()
        s.Placement = matrix(rows_ or self.rows[n]).multiply(s.Placement)
        return s

    def spec(self):
        m = self.m
        parts = []
        fixed_files = {}
        for k, n in enumerate(self.fixed):
            file = "base.step" if n == "housing" else f"fixed_{k:02d}.step"
            fixed_files[n] = file
            parts.append({"name": n, "file": file, "fixed": True})
        self.fixed_files = fixed_files
        for n in self.placed:
            e = m.entry(n)
            e["file"] = self.file_of[m.kinds[n]]
            e["placement"] = self.rows[n]
            e["weight"] = 0.0
            if m.kinds[n] == "planet":
                e["teeth"] = [{"mate": "housing", "play_deg": self.play_deg},
                              {"mate": "sun", "play_deg": self.play_deg}]
                if not self.play_deg:
                    e["teeth"] = [{"mate": "housing"}, {"mate": "sun"}]
            parts.append(dict(sorted(e.items(), key=lambda kv: ["name", "file"].index(kv[0]) if kv[0] in ("name", "file") else 2)))
        by_kind = {}
        for n in self.placed:
            by_kind.setdefault(m.kinds[n], []).append(n)
        swap = [sorted(v) for k, v in sorted(by_kind.items()) if len(v) > 1]
        groups = {}
        for n in self.placed:
            groups.setdefault(ot.group_of(n), []).append(n)
        self.groups = {g: sorted(v) for g, v in sorted(groups.items())}
        spec = {"version": 1, "output": OUTPUT, "parts_dir": "input/parts", "precision_mm": LIMIT, "limit_mm": LIMIT,
                "volume_rel": 0.002, "parts": parts, "swap": swap,
                "groups": {g: {"parts": v, "weight": 1.0} for g, v in self.groups.items()},
                "identified_weight": 0.0, "interference_weight": 1.0, "interference_depth_mm": 2 * LIMIT}
        return spec

    def write_parts(self, folder, with_fixed):
        for kind, file in self.file_of.items():
            export(self.file_shape(kind), folder / file)
        if with_fixed:
            for n, file in self.fixed_files.items():
                export(self.m.shapes[n], folder / file)

    def build(self):
        m = self.m
        if self.dir.exists():
            shutil.rmtree(self.dir)
        for sub in ("environment/input", "tests/verifier", "tests/inputs/input/parts", "solution", "cases", "source"):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)
        copy_common(self.dir, self.family)
        self.play_deg = 0.0
        if self.family == "phasing":
            tight = self.p["play_deg"] == "tight"
            half = min((m.window(f"planet_{k}")[1] - m.window(f"planet_{k}")[0]) / 2 for k in (1, 2, 3))
            self.play_deg = round(math.floor((half - 0.12) * 20) / 20, 2) if tight else self.p["play_deg"]
            for k in (1, 2, 3):
                lo, hi = m.window(f"planet_{k}")
                assert hi - lo > 2 * self.play_deg + 0.1, (k, lo, hi, self.play_deg)
        self.supplied()
        spec = self.spec()
        spec_path = self.dir / "tests" / "verifier" / "assembly.json"
        spec_path.write_text(json.dumps(spec, indent=1) + "\n")
        getattr(self, f"build_{self.family}")(spec, spec_path)
        (self.dir / "source" / "report.json").write_text(json.dumps(self.report, indent=1, default=str) + "\n")
        print("built", self.name, flush=True)

    # -- solution data shared by the families
    def solution_data(self):
        m = self.m
        parts = {}
        for n in self.placed:
            e = m.entry(n)
            parts[n] = {"kind": m.kinds[n], "file": self.file_of[m.kinds[n]], "rows": self.rows[n],
                        "label": self.labels[n], "group": ot.group_of(n),
                        **{k: e[k] for k in ("spin", "turns", "play") if k in e}}
        return {"parts": parts, "fixed": {n: {"label": self.labels[n]} for n in self.fixed},
                "windows": {f"planet_{k}": m.window(f"planet_{k}") for k in (1, 2, 3)},
                "tooth_deg": TOOTH_DEG, "sun_tooth_deg": SUN_TOOTH_DEG}

    def check_reference(self, spec_path, doc_or_shapes, what):
        passed, checks = grade(self.dir, spec_path, doc_or_shapes)
        bad = sorted(n for n, ok in passed.items() if not ok and n not in ("parts_in_place",))
        assert not bad, (what, bad, {n: checks[n]["message"] for n in bad})
        return passed, checks

    # ------------------------------------------------------------------------------------------- family: assembly
    def build_assembly(self, spec, spec_path):
        m, d = self.m, self.dir
        self.write_parts(d / "environment" / "input" / "parts", with_fixed=False)
        self.write_parts(d / "tests" / "inputs" / "input" / "parts", with_fixed=True)
        fixed_doc = d / "environment" / "input" / "fixed.FCStd"
        staged = Path("/workspace/input/fixed.FCStd")
        order = list(self.fixed)
        self.rng.shuffle(order)
        write_document(m.shapes, self.labels, order, staged, "Fixed")
        shutil.copy(staged, fixed_doc)
        # parts list: part numbers and quantities of the loose parts; the fixed parts by label
        rows_ = []
        for kind in sorted(self.file_of, key=lambda k: self.numbers[k]):
            count = sum(1 for n in self.placed if m.kinds[n] == kind)
            rows_.append(f"| {self.numbers[kind]} | {count} |")
        fixed_rows = [f"| {self.labels[n]} |" for n in sorted(self.fixed, key=lambda n: self.labels[n])]
        (d / "environment" / "input" / "parts-list.md").write_text(
            "# Parts list\n\nThe parts to place, by part number, with their quantities. The files in `parts/` are one per "
            "part number, under neutral names; which file is which part number is not given.\n\n"
            "| Part number | Quantity |\n|---|---|\n" + "\n".join(rows_) + "\n\n"
            "The parts already in place, in `fixed.FCStd` (each its own solid, labelled; `BASE` is the housing):\n\n"
            "| Label |\n|---|\n" + "\n".join(fixed_rows) + "\n")
        data = self.solution_data()
        data["fixed_doc"] = "/workspace/input/fixed.FCStd"
        (d / "solution" / "motions.json").write_text(json.dumps(data, indent=1) + "\n")
        (d / "solution" / "solve.py").write_text(SOLVE)
        (d / "solution" / "solve.sh").write_text(SOLVE_SH.format(main=OUTPUT, extra=""))
        (d / "tests" / "verifier" / "grade.py").write_text("import cadassembly\n\ncadassembly.main()\n")
        artifacts = [f"/workspace/{OUTPUT}"]
        (d / "tests" / "test.sh").write_text(test_sh(artifacts, False))
        whole = self.p["place"] is ALL
        n_groups = len(self.groups)
        (d / "task.toml").write_text(toml(d, self.name, self.description(), ["cad", "freecad", "assembly", "gears",
                                                                             "robotics", "long"],
                                          "assembly", self.p["timeout"], artifacts))
        (d / "instruction.md").write_text(self.instruction_assembly(whole, n_groups))
        # reference: the solved pose itself must pass every check
        shapes = {n: self.placed_shape(n) for n in self.placed}
        shapes.update({n: m.shapes[n] for n in self.fixed})
        self.check_reference(spec_path, shapes, "reference")
        self.cases_assembly(whole)

    def description(self):
        p = self.p
        if self.family == "assembly":
            return (f"Assemble {p['summary']} of an open-source planetary robot actuator from scrambled STEP parts "
                    f"under neutral names and a quantities-only parts list, by geometry alone ({len(self.placed)} "
                    f"parts of {len(self.file_of)} kinds to place), meshing the gears without overlap.")
        if self.family == "faults":
            return ("Find and correct the assembly faults in an open-source planetary robot actuator given as one "
                    "FreeCAD document (62 solids, labelled), telling faults from parts placed differently but rightly, "
                    "and report them.")
        return ("Turn the gears of an open-source planetary robot actuator, given assembled with its gears turned so "
                "their teeth clash, about their own axes until no teeth overlap and every planet keeps a stated "
                "backlash.")

    def instruction_assembly(self, whole, n_groups):
        pose = ("\n\nPose: the carrier turns about the Z axis. Set it so that one planet pin's axis passes through "
                "X = 0, Y = 27 mm." if whole else "")
        what = {"opentorque-assembly": "every part",
                "opentorque-gear-stage-assembly": "the gear stage (the sun gear and the three planet gears)",
                "opentorque-bearing-assembly": "the bearings (the crossed-roller output bearing and the three planet "
                                               "bearings, ball by ball) and the planet pins"}[self.name]
        groups = {"output_bearing": "the output bearing (crossed-roller bearing and retainer)",
                  "carrier": "the carrier (its three plates and the pins)", "sun_gear": "the sun gear",
                  "gear": "each planet gear, with its teeth clear of the sun's and the housing's",
                  "bearing": "each planet bearing"}
        listed = []
        for g in self.groups:
            key = g.split("_")[-1] if g.startswith("planet_") else g
            if groups[key] not in listed:
                listed.append(groups[key])
        return f"""Assemble {what} of a planetary robot actuator. `/workspace/input/fixed.FCStd` holds the parts already in their final positions, each its own solid; `BASE` is the housing, and its frame is the assembly's frame (millimetres). `/workspace/input/parts/` holds the parts to place: one file per part number, under a neutral name, moved to an arbitrary position and orientation. `/workspace/input/parts-list.md` gives the quantity of each part number, but not which file is which. There is no drawing and no list of positions: work out what each part is and where it goes from the geometry (mating faces, bores, holes, teeth).

{ACTUATOR}{pose}

Rules:
- Move parts only rigidly (no scaling, mirroring or editing). Use each part number exactly as many times as the list says, each copy as its own solid; keep every solid of `fixed.FCStd` unchanged in your file; add nothing else.
- A part is correctly placed when it meets all of these:
{rules("  ")}

Scoring: an equal share for each complete sub-system ({'; '.join(listed)}; {n_groups} in all), and one more share for no overlaps anywhere, in proportion to the share of parts placed correctly. A sub-system is complete only when every part in it is correctly placed, so one part out of place costs the whole sub-system. Parts placed correctly are reported beside the score, but do not raise it.

Save the assembly as `/workspace/{OUTPUT}`. The run has a fixed time limit; save a first version early and re-save as you add parts: only the file present when the time limit ends is graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py` (numpy is available). There is no network access.
"""

    def cases_assembly(self, whole):
        c = self.dir / "cases"
        P = set(self.placed)
        def has(*names):
            return all(n in P for n in names)
        case_file(c / "pass-respun.py", "Alternative: every part that turns in service at another angle about its own axis (planets by whole teeth, the sun by whole teeth, so the teeth stay clear), the balls of each bearing moved round their raceway together. Must score 1.", {"OPS": [["respin"]]})
        case_file(c / "pass-turned.py", "Alternative: every part other than a gear that may sit another way turned that way (end for end where the part is the same either way up; carrier plates a third of a turn; the retainer by its bolt pattern). Must score 1.", {"OPS": [["turn_all"]]})
        if has("planet_1"):
            case_file(c / "pass-planet-turned-over.py", "Alternative: one planet turned over (end for end) and turned on its axis to clear the sun's and the ring's teeth again: nothing else decides which way up a planet goes. Must score 1.", {"OPS": [["flip", "planet_1"], ["spin", "planet_1", self.m.planet_flip_spin]]})
        case_file(c / "pass-slid.py", "Alternative: every part that nothing holds along its axis slid most of the way to one end of its free play (pins, planet gears, shields). Must score 1.", {"OPS": [["slide_all"]]})
        case_file(c / "pass-perturbed.py", "Alternative: every placed part moved by 0.02 mm and turned by 0.005 degrees, well within the limit, the gears kept clear of each other. Must score 1.", {"OPS": [["perturb"]]})
        if has("planet_2"):
            case_file(c / "fail-planet-misphased.py", "Wrong: one planet turned 6 degrees about its axis, its teeth into the sun's and the ring's. Costs that planet's sub-system only.", {"OPS": [["spin", "planet_2", 6.0]]}, expect=self.expect_assembly(["planet_2"], mis=True))
            lo, hi = self.m.window("planet_2")
            case_file(c / "fail-planet-touching.py", f"Wrong: one planet turned just past the edge of its clear range ({hi + 0.08:.2f} degrees), its teeth overlapping a mate's by a sliver. Costs that planet's sub-system only.", {"OPS": [["spin", "planet_2", round(hi + 0.08, 3)]]}, expect=self.expect_assembly(["planet_2"], mis=True))
        if has("sun"):
            case_file(c / "fail-sun-reversed.py", "Wrong: the sun gear end for end, its flange into the planets.", {"OPS": [["flip", "sun"]]})
            case_file(c / "fail-sun-height.py", "Wrong: the sun gear 0.3 mm above its stated height.", {"OPS": [["slide_by", "sun", 0.3]]}, expect=self.expect_assembly(["sun"]))
            case_file(c / "fail-sun-misphased.py", "Wrong: the sun gear turned half a tooth: its teeth into all three planets'. Costs the three planets' sub-systems.", {"OPS": [["spin", "sun", SUN_TOOTH_DEG / 2]]})
        if has("carrier_c"):
            case_file(c / "fail-end-plate-reversed.py", "Wrong: the carrier's end plate end for end.", {"OPS": [["flip", "carrier_c"]]})
        if has("retainer"):
            case_file(c / "fail-retainer-reversed.py", "Wrong: the bearing retainer end for end, into the crossed-roller bearing.", {"OPS": [["flip", "retainer"]]})
        if whole:
            case_file(c / "fail-pose-off.py", "Wrong: the carrier with everything it carries 10 degrees off the stated pose about the Z axis (the planets turned on their axes to clear the housing's teeth again).", {"OPS": [["orbit", 10.0]]})
            case_file(c / "fail-output-plate-shifted.py", "Wrong: the carrier's output plate 0.3 mm off its axis, sideways: its holes off the pins' axes.", {"OPS": [["move", "carrier_a", [0.3, 0.0, 0.0]]]})
        if has("pb1_ball_01"):
            case_file(c / "fail-ball-off-raceway.py", "Wrong: one ball 0.3 mm out of its raceway (towards the bearing's axis), into the inner ring. Costs that bearing's sub-system.", {"OPS": [["move_radial", "pb1_ball_01", -0.3]]})
            case_file(c / "fail-balls-crowded.py", "Wrong: two balls of one bearing pushed into each other round the raceway (each on its raceway, so only the overlap check fails).", {"OPS": [["crowd", 2]]})
        if has("pin_1"):
            case_file(c / "fail-pin-sunk.py", "Wrong: one pin pushed 0.5 mm into the end plate (past the bottom of its blind hole).", {"OPS": [["slide_by", "pin_1", -0.5]]})
        if has("xr_inner"):
            case_file(c / "fail-xr-inner-lifted.py", "Wrong: the crossed-roller bearing's inner ring lifted 0.3 mm off its seat on the middle plate.", {"OPS": [["slide_by", "xr_inner", 0.3]]})
        if has("pb2_inner"):
            case_file(c / "fail-inner-ring-off-pin-axis.py", "Wrong: a planet bearing's inner ring 0.15 mm off its pin's axis, sideways.", {"OPS": [["move", "pb2_inner", [0.0, 0.15, 0.0]]]})

    def expect_assembly(self, wrong, mis=False):
        """The score when the parts ``wrong`` each cost their own sub-system and nothing overlaps elsewhere: the
        complete groups plus no_interference, whose weight is the share of parts in place (a misphased planet's pairs
        with its mates are judged by the planet's own check, so no_interference still passes)."""
        groups = set(self.groups)
        bad = {ot.group_of(n) for n in wrong}
        share = (len(self.placed) - len(wrong)) / len(self.placed)
        return round((len(groups - bad) + share) / (len(groups) + share), 9)

    # ------------------------------------------------------------------------------------------- doc families
    def as_built(self, ops):
        """{name: shape} with ``ops`` applied to the solved pose; returns shapes and the names each op moved."""
        m = self.m
        shapes = {n: self.placed_shape(n) for n in self.placed}
        shapes["housing"] = m.shapes["housing"]
        moved = []
        for op in ops:
            moved.append(apply_op(m, shapes, op, self))
        return shapes, moved

    def write_doc_task(self, spec, spec_path, shapes, input_name):
        m, d = self.m, self.dir
        self.write_parts(d / "tests" / "inputs" / "input" / "parts", with_fixed=True)
        order = sorted(shapes)
        self.rng.shuffle(order)
        staged = Path("/workspace/input") / input_name
        write_document(shapes, self.labels, order, staged)
        target = d / "environment" / "input" / input_name
        shutil.copy(staged, target)
        with zipfile.ZipFile(target) as archive:
            text = archive.read("Document.xml").decode()
            for name in m.names:
                if "_" in name:
                    assert name not in text, f"internal name {name} in the document"
        by_number = {}
        for n, label in self.labels.items():
            if n != "housing":
                by_number.setdefault(label.rsplit("-", 1)[0], []).append(label)
        lines = [f"| {number} | {len(ls)} | {', '.join(sorted(ls))} |" for number, ls in sorted(by_number.items())]
        (d / "environment" / "input" / "parts-list.md").write_text(
            "# Parts list\n\n"
            f"Every part in `{input_name}`, by part number. Each copy is its own solid in the document, labelled with "
            "its part number and copy number. `BASE` is the housing: it is in its final position and defines the "
            "assembly's frame.\n\n"
            "| Part number | Quantity | Labels |\n|---|---|---|\n" + "\n".join(lines) + "\n")
        return target

    def kept_and_failing(self, passed):
        groups = list(self.groups)
        failing = sorted(g for g in groups if not passed[g])
        kept = sorted(g for g in groups if passed[g]) + [c for c in ("parts_identified",) if passed[c]]
        return failing, kept

    def build_faults(self, spec, spec_path):
        m, d = self.m, self.dir
        harmless_ops = self.p["harmless"]
        fault_ops = self.p["faults"]
        shapes, moved_h = self.as_built(harmless_ops)
        after_harmless = {n: s.copy() for n, s in shapes.items()}
        moved_f = [apply_op(m, shapes, op, self) for op in fault_ops]
        assert not ({n for ns in moved_h for n in ns} & {n for ns in moved_f for n in ns})
        # every fault is seen in the geometry: the faulty part overlaps another part as built
        seen = {}
        for op, names in zip(fault_ops, moved_f):
            seen[op["id"]] = {n: overlaps(shapes, n, shapes[n]) for n in names}
            assert all(seen[op["id"]].values()), (op["id"], seen[op["id"]])
        target = self.write_doc_task(spec, spec_path, shapes, "actuator-as-built.FCStd")
        passed, checks = grade(d, spec_path, target)
        fault_groups = {op["id"]: sorted({ot.group_of(n) for n in names}) for op, names in zip(fault_ops, moved_f)}
        failing, kept = self.kept_and_failing(passed)
        assert failing == sorted({g for gs in fault_groups.values() for g in gs}), (failing, fault_groups)
        assert sum(len(v) for v in fault_groups.values()) == len(failing)
        for op, names in zip(harmless_ops, moved_h):
            assert all(passed[ot.group_of(n)] for n in names), op["id"]
        key = {"faults": [{"id": op["id"], "groups": fault_groups[op["id"]], "labels": [self.labels[n] for n in ns],
                           "says": op["says"]} for op, ns in zip(fault_ops, moved_f)],
               "harmless": [{"id": op["id"], "labels": [self.labels[n] for n in ns], "says": op["says"]}
                            for op, ns in zip(harmless_ops, moved_h)],
               "kept": kept, "labels": sorted(self.labels.values()),
               "repair_weight": 4, "report_weight": 1, "max_labels_per_entry": 4}
        (d / "tests" / "verifier" / "fault-key.json").write_text(json.dumps(key, indent=1) + "\n")
        data = self.solution_data()
        data["input"] = "/workspace/input/actuator-as-built.FCStd"
        data["faults"] = {op["id"]: {n: rows(after_harmless[n].Placement) for n in ns}
                          for op, ns in zip(fault_ops, moved_f)}
        data["harmless"] = {op["id"]: {n: rows(self.placed_shape(n).Placement) for n in ns}
                            for op, ns in zip(harmless_ops, moved_h)}
        data["report"] = [{"parts": [self.labels[n] for n in ns], "description": op["says"]}
                          for op, ns in zip(fault_ops, moved_f)]
        data["harmless_report"] = [{"parts": [self.labels[n] for n in ns], "description": op["says"]}
                                   for op, ns in zip(harmless_ops, moved_h)]
        (d / "solution" / "motions.json").write_text(json.dumps(data, indent=1) + "\n")
        (d / "solution" / "solve.py").write_text(SOLVE)
        (d / "solution" / "solve.sh").write_text(SOLVE_SH.format(main=OUTPUT, extra="test -s /workspace/faults.json\n"))
        (d / "tests" / "verifier" / "grade.py").write_text(GRADE_FAULTS.format(
            report=" and the fault report", read='ff.read_report(cc.WORKSPACE / "faults.json")'))
        artifacts = [f"/workspace/{OUTPUT}", "/workspace/faults.json"]
        (d / "tests" / "test.sh").write_text(test_sh(artifacts, True))
        (d / "task.toml").write_text(toml(d, self.name, self.description(),
                                          ["cad", "freecad", "assembly", "fault-finding", "gears", "robotics", "long"],
                                          "assembly fault-finding", self.p["timeout"], artifacts,
                                          "# Scoring (tests/lib/faultfind.py, weights in tests/verifier/fault-key.json): "
                                          "80 % repairs, 20 % report.\n"))
        (d / "instruction.md").write_text(self.instruction_faults())
        self.report.update({"input_failing": failing, "fault_groups": fault_groups, "faults_seen_as_overlaps": seen,
                            "input_messages": {g: checks[g]["message"] for g in self.groups}})
        # reference: the repaired assembly passes everything
        fixed = dict(shapes)
        for op, ns in zip(fault_ops, moved_f):
            for n in ns:
                fixed[n] = after_harmless[n]
        self.check_reference(spec_path, fixed, "reference")
        self.cases_faults(key)

    def instruction_faults(self):
        return f"""`/workspace/input/actuator-as-built.FCStd` is a planetary robot actuator, assembled, but with mistakes made in the assembly. Find them and correct them. Every part is in the document as its own solid, labelled with its part number and copy number; `/workspace/input/parts-list.md` lists them. `BASE` is the housing, in its final position: its frame is the assembly's frame (millimetres). There is no drawing: judge each part's placement from the geometry (mating faces, bores, holes, teeth).

{ACTUATOR} The carrier's turn about the Z axis is right as given.

The answer is checked part by part. A part is correctly placed when:
{rules()}

A part placed in another of the ways that are right (a symmetric part turned, identical parts exchanged, a part elsewhere in its free play) is not a mistake: leave it, and do not report it. Parts that are correctly placed in the given document must still be correctly placed in yours.

Deliver:
- `/workspace/{OUTPUT}`: the corrected assembly. Move parts only rigidly (no scaling, mirroring or editing); keep every part of the document, each as its own closed solid, and add nothing. If `BASE` is moved or any solid is open, the score is 0.
- `/workspace/faults.json`: the mistakes you found, one entry per mistake, naming the part or parts placed wrongly (at most four labels per entry, each a label from the parts list): `{{"faults": [{{"parts": ["P-5150-01"], "description": "one line: what is wrong"}}]}}`. The description is not graded.

Scoring: 80 % for the assembly, by sub-system (the output bearing with its retainer; the carrier with its pins; each planet bearing; each planet gear; the sun gear): a share for each mistake whose sub-system is complete afterwards, less one share for each sub-system that was right in the given document and is not in yours (a part missing or a solid added counts as one more). A sub-system is complete when every part in it is correctly placed. 20 % for the report: a share for each mistake named (an entry names a mistake when it lists at least one of the parts placed wrongly), less one share for each entry that names no mistake, lists a part placed in another right way, lists a label not in the parts list, or lists more than four labels. Neither part goes below zero. A missing `faults.json` loses only the report's share.

The run has a fixed time limit; save a first version early and re-save as you go: only the files present when the time limit ends are graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py` (numpy is available). There is no network access.
"""

    def cases_faults(self, key):
        c = self.dir / "cases"
        ids = [f["id"] for f in key["faults"]]
        n = len(ids)
        case_file(c / "fail-untouched.py", "Wrong: the given document saved unchanged, no report. Must score 0.", {"FIX": [], "REPORT": None}, expect=0)
        case_file(c / "fail-fixed-no-report.py", f"Wrong: every fault fixed, no report. Must score 0.8.", {"REPORT": None}, expect=0.8)
        case_file(c / "fail-report-only.py", "Wrong: nothing fixed, the full report. Must score 0.2.", {"FIX": []}, expect=0.2)
        for k, fid in enumerate(ids):
            case_file(c / f"fail-fixed-{fid.replace('_', '-')}-only.py", f"Wrong: only the fault {fid} fixed, and only it reported. Must score {1 / n:g}.", {"FIX": [fid], "REPORT": "fixed"}, expect=round(1 / n, 9))
        case_file(c / "fail-fixed-but-broke-one.py", "Wrong: every fault fixed and reported, but a correct sub-system broken (a pin pushed 0.5 mm past the bottom of its hole, into the end plate). Must score 0.8 * (n - 1) / n + 0.2.", {"BREAK": True}, expect=round(0.8 * (n - 1) / n + 0.2, 9))
        case_file(c / "fail-report-harmless.py", "Wrong: every fault fixed and reported, plus one harmless difference reported as a fault. Must score 0.8 + 0.2 * (n - 1) / n.", {"REPORT": "plus_harmless"}, expect=round(0.8 + 0.2 * (n - 1) / n, 9))
        case_file(c / "fail-report-spam.py", "Wrong: nothing fixed, every part reported, one entry each. Must score 0.", {"FIX": [], "REPORT": "spam"}, expect=0)
        case_file(c / "pass-fixed-otherwise.py", "Alternative: every fault fixed in another right way (gears and pins at another angle about their axes, planets by whole teeth; plates and the retainer by one of their equally right turns), with the full report. Must score 1.", {"ALT": True})
        case_file(c / "pass-harmless-restored.py", "Alternative: every fault fixed and reported, and every harmless difference put back to the reference placement. Must score 1.", {"RESTORE": True})

    def build_phasing(self, spec, spec_path):
        m, d = self.m, self.dir
        # The reference: the solved pose with each planet turned to the middle of its clear range (the solved pose
        # itself clears every mesh, with less backlash on one side than this family asks for).
        self.centre = {f"planet_{k}": round(sum(m.window(f"planet_{k}")) / 2, 4) for k in (1, 2, 3)}
        centred = [{"op": "spin", "parts": [n], "deg": deg} for n, deg in self.centre.items()]
        reference, _ = self.as_built(centred)
        ops = [{"op": "misphase", "parts": [n], "deg": deg} for n, deg in self.p["turn"].items()]
        shapes = {n: s.copy() for n, s in reference.items()}
        for op in ops:
            apply_op(m, shapes, op, self)
        target = self.write_doc_task(spec, spec_path, shapes, "actuator-as-built.FCStd")
        passed, checks = grade(d, spec_path, target)
        failing, kept = self.kept_and_failing(passed)
        planets = [f"planet_{k}" for k in (1, 2, 3)]
        assert all(g.startswith("planet_") and g.endswith("_gear") for g in failing), failing
        key = {"faults": [{"id": g, "groups": [g], "labels": [self.labels[g[:-5]]],
                           "says": "teeth clear, with backlash"} for g in failing],
               "harmless": [], "kept": kept, "labels": sorted(self.labels.values()),
               "repair_weight": 1, "report_weight": 0, "max_labels_per_entry": 4}
        (d / "tests" / "verifier" / "fault-key.json").write_text(json.dumps(key, indent=1) + "\n")
        data = self.solution_data()
        data["input"] = "/workspace/input/actuator-as-built.FCStd"
        data["faults"] = {n: {n: rows(reference[n].Placement)} for n in self.p["turn"]}
        data["play_deg"] = self.play_deg
        (d / "solution" / "motions.json").write_text(json.dumps(data, indent=1) + "\n")
        (d / "solution" / "solve.py").write_text(SOLVE)
        (d / "solution" / "solve.sh").write_text(SOLVE_SH.format(main=OUTPUT, extra=""))
        (d / "tests" / "verifier" / "grade.py").write_text(GRADE_FAULTS.format(report="", read="[], None"))
        artifacts = [f"/workspace/{OUTPUT}"]
        (d / "tests" / "test.sh").write_text(test_sh(artifacts, False))
        (d / "task.toml").write_text(toml(d, self.name, self.description(),
                                          ["cad", "freecad", "gears", "phasing", "robotics"],
                                          "gear phasing", self.p["timeout"], artifacts,
                                          "# Scoring (tests/lib/faultfind.py with no report): an equal share per "
                                          "planet that clashes in the input and is right in the answer, less one per "
                                          "sub-system broken.\n"))
        (d / "instruction.md").write_text(self.instruction_phasing(len(failing)))
        self.report.update({"input_failing": failing, "play_deg": self.play_deg,
                            "windows_deg": {p: m.window(p) for p in planets},
                            "input_messages": {g: checks[g]["message"] for g in self.groups}})
        self.report["reference_turns_deg"] = self.centre
        self.check_reference(spec_path, reference, "reference")
        self.cases_phasing(failing)

    def instruction_phasing(self, n_failing):
        return f"""`/workspace/input/actuator-as-built.FCStd` is a planetary robot actuator, assembled, but with some of its gears turned about their own axes so that their teeth clash. Turn the gears so that they mesh. Every part is in the document as its own solid, labelled with its part number and copy number; `/workspace/input/parts-list.md` lists them. `BASE` is the housing: its frame is the assembly's frame (millimetres).

{ACTUATOR} Every part other than the gears is right as given, and every gear is on its right axis at its right height: only their turns about their own axes are wrong.

A gear is right when it sits where it is given except for its turn about its own axis (within 0.05 mm), and:
- its teeth do not overlap the teeth of any gear they mesh with (for a planet: the sun's and the housing's internal teeth);
- backlash: each planet can turn at least {self.play_deg:g} degrees each way about its own axis, from where you leave it, with the sun and the housing held where you leave them, before any of its teeth overlaps a tooth of the sun or of the housing.

Turn gears only about their own axes; move nothing else. Keep every part of the document, each as its own closed solid, and add nothing. If `BASE` is moved or any solid is open, the score is 0.

Save the corrected assembly as `/workspace/{OUTPUT}`.

Scoring: by sub-system (the output bearing with its retainer; the carrier with its pins; each planet bearing; each planet gear; the sun gear). A planet gear's sub-system is complete when the planet is right as above. A share for each planet whose teeth clash in the given document (or miss the backlash) and are right in yours, less one share for each sub-system that was right in the given document and is not in yours (a part missing or a solid added counts as one more); never below zero.

The run has a fixed time limit; save a first version early and re-save as you go: only the file present when the time limit ends is graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py` (numpy is available). There is no network access.
"""

    def cases_phasing(self, failing):
        """Spins in the cases are from the reference (each planet in the middle of its clear range)."""
        c = self.dir / "cases"
        n = len(failing)
        m = self.m
        win = {k: m.window(f"planet_{k}") for k in (1, 2, 3)}
        def rel(k, deg):           # a turn from the solved pose, as a turn from the reference
            return round(deg - self.centre[f"planet_{k}"], 4)
        case_file(c / "fail-untouched.py", "Wrong: the given document saved unchanged. Must score 0.", {"FIX": []}, expect=0)
        left = [g for g in self.p["turn"] if g.startswith("planet_")]
        if left and n > 1 and "sun" not in self.p["turn"]:
            case_file(c / "fail-one-planet-left.py", f"Wrong: every gear turned back except {left[0]}. Must score {(n - 1) / n:g}.", {"FIX": [g for g in self.p["turn"] if g != left[0]]}, expect=round((n - 1) / n, 9))
        if "sun" in self.p["turn"]:
            case_file(c / "fail-sun-left.py", "Wrong: every planet turned back, the sun left as given: its teeth still clash with the planets'. Must score 0.", {"FIX": [g for g in self.p["turn"] if g != "sun"]}, expect=0)
        lo, hi = win[1]
        case_file(c / "fail-no-backlash.py", f"Wrong: every gear right except one planet, turned {hi - self.play_deg / 2:.3f} degrees from the solved pose: inside its clear range, but with only {self.play_deg / 2:g} degrees of play on one side. Must score (n - 1) / n.", {"OPS": [["spin", "planet_1", rel(1, hi - self.play_deg / 2)]]}, expect=round((n - 1) / n, 9))
        case_file(c / "fail-teeth-touching.py", f"Wrong: every gear right except one planet, turned just past the edge of its clear range, its teeth into a mate's by a sliver. Must score (n - 1) / n.", {"OPS": [["spin", "planet_2", rel(2, win[2][1] + 0.08)]]}, expect=round((n - 1) / n, 9))
        case_file(c / "fail-carrier-moved.py", "Wrong: every gear right, but the carrier's end plate moved 0.3 mm down (a sub-system that was right is now wrong). Must score (n - 1) / n.", {"OPS": [["slide_by", "carrier_c", -0.3]]}, expect=round((n - 1) / n, 9))
        case_file(c / "fail-planet-shifted.py", "Wrong: every gear right, but one planet moved 0.2 mm sideways off its bearing's axis to clear its teeth (only turns are allowed). Must score (n - 1) / n.", {"OPS": [["move", "planet_3", [0.2, 0.0, 0.0]]]}, expect=round((n - 1) / n, 9))
        case_file(c / "pass-other-teeth.py", "Alternative: every gear right, each at another tooth (planets and sun by whole teeth). Must score 1.", {"OPS": [["spin", "planet_1", TOOTH_DEG * 3], ["spin", "planet_2", -TOOTH_DEG * 5], ["spin", "planet_3", TOOTH_DEG], ["spin", "sun", SUN_TOOTH_DEG * 2]]})
        case_file(c / "pass-just-enough.py", f"Alternative: every planet turned near an edge of the allowed range ({self.play_deg:g} degrees of play plus 0.02 on one side), the first and third one way, the second the other. Must score 1.", {"OPS": [["spin", "planet_1", rel(1, win[1][0] + self.play_deg + 0.06)], ["spin", "planet_2", rel(2, win[2][1] - self.play_deg - 0.06)], ["spin", "planet_3", rel(3, win[3][0] + self.play_deg + 0.06)]]})
        case_file(c / "pass-slid.py", "Alternative: every gear right, two planets slid along their axes within their free play. Must score 1.", {"OPS": [["slide_by", "planet_1", 0.1], ["slide_by", "planet_2", -0.1]]})


def apply_op(m, shapes, op, task):
    """Apply one fault or harmless operation to ``shapes``; returns the names of the parts it moved."""
    kind = op["op"]
    if kind == "spin_set":
        k = op["bearing"]
        x, y = ot.axis_of(k)
        names = sorted(n for n in shapes if n.startswith(f"pb{k}_ball_"))
        for n in names:
            shapes[n].rotate(V(x, y, 0), V(0, 0, 1), op["deg"])
        return names
    for n in op["parts"]:
        p = m.point[n]
        if kind in ("misphase", "spin"):
            shapes[n].rotate(V(p[0], p[1], 0), V(0, 0, 1), op["deg"])
        elif kind == "flip":
            c = shapes[n].CenterOfMass
            shapes[n].rotate(V(p[0], p[1], c.z), V(1, 0, 0), 180)
        elif kind == "turn":
            t = m.entry(n)["turns"][op["turn"]]
            shapes[n].rotate(V(*t["point"]), V(*t["axis"]), t["angle"])
        elif kind == "shift":
            shapes[n].translate(V(0, 0, op["mm"]))
        elif kind == "radial":
            c = shapes[n].CenterOfMass
            d = V(c.x - p[0], c.y - p[1], 0)
            d.normalize()
            shapes[n].translate(d * op["mm"])
        elif kind == "slide":
            play = m.play(n)
            d = op["frac"] * (play["max"] if op["frac"] > 0 else -play["min"])
            shapes[n].translate(V(0, 0, d))
        else:
            raise ValueError(kind)
    return list(op["parts"])


SOLVE_SH = """#!/usr/bin/env bash
# Reference solution: see solve.py.
set -euo pipefail
cad-run /solution/solve.py
test -s /workspace/{main}
{extra}"""

SOLVE = (HERE / "solve_template.py").read_text() if (HERE / "solve_template.py").exists() else ""


def main():
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    if args[0] == "analyse":
        analyse(args[1])
    elif args[0] == "merge":
        merge()
    elif args[0] == "build":
        model = Model()
        for name in args[1:] or list(TASKS):
            Task(model, name, TASKS[name]).build()
    else:
        raise SystemExit(__doc__)


main()
