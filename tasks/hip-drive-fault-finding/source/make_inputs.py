"""Make this task's inputs and answer key (run once by the task author; never by the agent or the verifier).

    docker build -t fault-finding-agent tasks/hip-drive-fault-finding/environment
    docker run --rm --network none -v "$PWD/tasks":/t -w /t --user root fault-finding-agent \\
        cad-run hip-drive-fault-finding/source/make_inputs.py

Built on the task ``hip-drive-assembly`` (its folder must sit beside this one) and reusing its work: its supplied
STEP parts, its answer key (``tests/verifier/assembly.json``, copied here unchanged, so the corrected assembly is
graded by the same checks), its reference motions and its free-play, ring and stack-order data
(``solution/motions.json``), and its part numbers (``source/report.json``). Nothing is measured again here.

The variant is the declarative ``VARIANT`` below: the faults put into the assembly and the harmless differences
(placements other than the reference that the answer key accepts). Each entry names an operation and the parts
it moves, in the assembly task's part names:

- ``flip``: the part end for end about an axis square to its own, through its centre of mass;
- ``spin``: the part turned ``angle`` degrees about its own spin axis;
- ``half_turn``: the part turned 180 degrees about an axis parallel to ``axis_of``'s axis, through the midpoint of
  the parts ``between`` (an encoder module the other way its two screw holes fit);
- ``turn``: the part's declared equally-right turn number ``turn`` (from the answer key);
- ``stack``: the drive ``unit``'s declared other stack order number ``option`` (from the answer key).

Each fault comes from a wrong case of the assembly task (cases/fail-*.py), each harmless difference from a right
one (cases/pass-*.py), so the grader's verdict on each is already proved there. This script checks again, on the
document it writes, that the grader fails exactly the faults' sub-systems and passes every other one.

Writes environment/input/pelvis-as-built.FCStd (every part as its own solid, labelled with its part number and
copy number, in a shuffled order), environment/input/parts-list.md, tests/verifier/fault-key.json (the answer key
for faultfind.py), solution/fixes.json (placements for the reference solution and the cases) and
source/report.json (what was checked).
"""

import json
import os
from pathlib import Path
import random
import shutil
import sys
import zipfile

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
BASE = TASK.parent / "hip-drive-assembly"
os.environ["CAD_TESTS"] = str(TASK / "tests")
sys.path.insert(0, str(TASK / "tests" / "lib"))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import cadassembly as ca  # noqa: E402
import cadcheck as cc  # noqa: E402

V = App.Vector
SEED = 5
INPUT = "pelvis-as-built.FCStd"
REPAIR_WEIGHT, REPORT_WEIGHT = 4, 1          # 80 % for the repaired assembly, 20 % for the report
MAX_LABELS = 4                               # labels one report entry may name

VARIANT = {
    "faults": [
        {"id": "rotor_reversed", "op": "flip", "parts": ["hipl_rotor"],
         "says": "left abduction drive: rotor end for end, its bell running into the stator"},
        {"id": "encoder_turned", "op": "half_turn", "parts": ["hipr_encoder_module"], "axis_of": "hipr_motor_shaft",
         "between": ["hipr_screw_plastic_1", "hipr_screw_plastic_2"],
         "says": "right abduction drive: encoder module the other way its two screw holes fit, off the code wheel"},
        {"id": "rollers_reversed", "op": "flip", "parts": ["flex_roller_1", "flex_roller_2"],
         "says": "flexion drive: both tensioner rollers end for end, their lips away from their bearings"},
        {"id": "bore_clocked", "op": "spin", "parts": ["flex_pulley_bore"], "angle": 15,
         "says": "flexion drive: toothed-bore pulley turned 15 degrees, its bore teeth into its shaft pulley's teeth"},
    ],
    "harmless": [
        {"id": "back_panel_turned_over", "op": "turn", "parts": ["body_back_panel"], "turn": 0,
         "says": "back panel turned over about its mid-plane: every hole lines up, only empty pockets face the other way"},
        {"id": "pocket_ring_flipped", "op": "flip", "parts": ["flex_ring_pocket_3"],
         "says": "flexion drive: the plain ring behind the stator bearing end for end"},
        {"id": "stack_order", "op": "stack", "unit": "hipr", "option": 0,
         "says": "right abduction drive: the plain ring on the other side of the stator bearing"},
    ],
}

DATA = json.loads((BASE / "solution" / "motions.json").read_text())
MOTIONS = DATA["parts"]
NUMBERS = json.loads((BASE / "source" / "report.json").read_text())["files"]   # supplied file -> part number
PARTS = BASE / "tests" / "inputs" / "input" / "parts"


def rows(placement):
    m = placement.toMatrix()
    return [[m.A11, m.A12, m.A13, m.A14], [m.A21, m.A22, m.A23, m.A24], [m.A31, m.A32, m.A33, m.A34]]


def matrix(r):
    return App.Placement(App.Matrix(*r[0], *r[1], *r[2], 0, 0, 0, 1))


_files = {}


def read(file):
    if file not in _files:
        _files[file] = Part.read(str(PARTS / file)).Solids[0]
    return _files[file].copy()


def canonical():
    shapes = {"base": read("base.step")}
    for name, m in MOTIONS.items():
        shape = read(m["file"])
        shape.Placement = matrix(m["rows"]).multiply(shape.Placement)
        shapes[name] = shape
    return shapes


def apply(shapes, entry):
    """Apply one VARIANT entry; returns the names of the parts it moved."""
    op = entry["op"]
    if op == "stack":
        option = DATA["stack_options"][entry["unit"]][entry["option"]]
        for name, v in option.items():
            shapes[name].translate(V(*v))
        return sorted(option)
    for name in entry["parts"]:
        m, shape = MOTIONS[name], shapes[name]
        if op == "flip":
            a = V(*m["axis"])
            b = a.cross(V(1, 0, 0)) if abs(a.x) < 0.9 else a.cross(V(0, 1, 0))
            shape.rotate(shape.CenterOfMass, b, 180)
        elif op == "spin":
            shape.rotate(V(*m["spin"]["point"]), V(*m["spin"]["axis"]), entry["angle"])
        elif op == "half_turn":
            mid = (shapes[entry["between"][0]].CenterOfMass + shapes[entry["between"][1]].CenterOfMass) * 0.5
            shape.rotate(mid, V(*MOTIONS[entry["axis_of"]]["axis"]), 180)
        elif op == "turn":
            t = m["turns"][entry["turn"]]
            shape.rotate(V(*t["point"]), V(*t["axis"]), t["angle"])
        else:
            raise ValueError(op)
    return list(entry["parts"])


def labels_for(rng):
    """{part name: label}: part number and copy number, copies numbered in a seeded order."""
    by_file = {}
    for name, m in sorted(MOTIONS.items()):
        by_file.setdefault(m["file"], []).append(name)
    out = {"base": "BASE"}
    for file, names in by_file.items():
        rng.shuffle(names)
        for k, name in enumerate(names, 1):
            out[name] = f"{NUMBERS[file]}-{k:02d}"
    return out


def write_document(shapes, labels, order, path):
    doc = App.newDocument("Pelvis")
    for prop in ("CreatedBy", "Comment", "Company", "License", "LicenseURL"):
        setattr(doc, prop, "")
    for name in order:
        obj = doc.addObject("Part::Feature", labels[name].replace("-", "_"))
        obj.Label = labels[name]
        obj.Shape = shapes[name]
    doc.recompute()
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveAs(str(path))
    App.closeDocument(doc.Name)


def grade(path):
    """The assembly grader's checks on a saved document, as {name: pass}."""
    spec = ca.load_spec(TASK / "tests" / "verifier" / ca.SPEC_NAME)
    ctx = cc.Context()
    doc = cc.open_document(path)
    ca.grade_shapes(ctx, spec, cc.visible_shapes(doc), ca.supplied_parts(ctx, spec))
    App.closeDocument(doc.Name)
    return {n: c["pass"] for n, c in ctx.checks.items() if not c["required"]}, ctx.checks


def main():
    rng = random.Random(SEED)
    spec = ca.load_spec(BASE / "tests" / "verifier" / ca.SPEC_NAME)
    groups = spec["groups"]
    shapes = canonical()
    reference = {n: s.Placement for n, s in shapes.items()}

    harmless, faults = [], []
    for entry in VARIANT["harmless"]:
        harmless.append((entry, apply(shapes, entry)))
    after_harmless = {n: s.Placement for n, s in shapes.items()}
    for entry in VARIANT["faults"]:
        faults.append((entry, apply(shapes, entry)))
    moved_twice = {n for _, ns in harmless for n in ns} & {n for _, ns in faults for n in ns}
    assert not moved_twice, moved_twice

    labels = labels_for(rng)
    order = sorted(shapes)
    rng.shuffle(order)

    # The input: written in the agent's own workspace path, so the document records nothing else.
    staged = Path("/workspace/input") / INPUT
    write_document(shapes, labels, order, staged)
    target = TASK / "environment" / "input" / INPUT
    shutil.copy(staged, target)
    with zipfile.ZipFile(target) as archive:
        text = archive.read("Document.xml").decode()
        for name in MOTIONS:
            assert name not in text, f"internal name {name} in the document"

    # The parts list: part numbers, quantities and the labels of the copies.
    by_number = {}
    for name, label in labels.items():
        if name != "base":
            by_number.setdefault(label.rsplit("-", 1)[0], []).append(label)
    lines = [f"| {number} | {len(ls)} | {', '.join(sorted(ls))} |" for number, ls in sorted(by_number.items())]
    (TASK / "environment" / "input" / "parts-list.md").write_text(
        "# Parts list\n\n"
        f"Every part in `{INPUT}`, by part number. Each copy is its own solid in the document, labelled\n"
        "with its part number and copy number. `BASE` is the body's front panel: it is in its final position\n"
        "and defines the assembly's frame.\n\n"
        "| Part number | Quantity | Labels |\n|---|---|---|\n" + "\n".join(lines) + "\n")

    # Check the variant with the grader itself: exactly the faults' sub-systems fail.
    passed, checks = grade(target)
    group_of = {p: g for g, spec_g in groups.items() for p in spec_g["parts"]}
    fault_groups = {e["id"]: sorted({group_of[n] for n in ns}) for e, ns in faults}
    failing_groups = sorted(g for g in groups if not passed[g])
    assert failing_groups == sorted({g for gs in fault_groups.values() for g in gs}), (failing_groups, fault_groups)
    assert len({g for gs in fault_groups.values() for g in gs}) == sum(len(gs) for gs in fault_groups.values())
    for entry, names in harmless:
        assert all(passed[group_of[n]] for n in names), entry["id"]
    assert passed["parts_identified"]
    kept = sorted(g for g in groups if passed[g])
    kept += [c for c in ("parts_identified", "no_interference") if passed[c]]
    print("failing", failing_groups, "kept", len(kept), "interference", passed["no_interference"], flush=True)

    key = {"faults": [{"id": e["id"], "groups": fault_groups[e["id"]], "labels": [labels[n] for n in ns],
                       "says": e["says"]} for e, ns in faults],
           "harmless": [{"id": e["id"], "labels": [labels[n] for n in ns], "says": e["says"]} for e, ns in harmless],
           "kept": kept, "labels": sorted(labels.values()),
           "repair_weight": REPAIR_WEIGHT, "report_weight": REPORT_WEIGHT, "max_labels_per_entry": MAX_LABELS}
    (TASK / "tests" / "verifier" / "fault-key.json").write_text(json.dumps(key, indent=1) + "\n")

    # For the reference solution and the cases: by label, the placement that fixes each fault (the reference),
    # each faulty part's spin axis there (another equally right fix), and the placements that undo each harmless
    # difference. Placements are of the document object (its shape's local frame is the supplied file's).
    def spin(n):
        s = MOTIONS[n]["spin"]
        return s and {"axis": s["axis"], "point": s["point"]}

    fixes = {
        "faults": {e["id"]: {labels[n]: {"placement": rows(after_harmless[n]), "spin": spin(n)} for n in ns}
                   for e, ns in faults},
        "harmless": {e["id"]: {labels[n]: rows(reference[n]) for n in ns} for e, ns in harmless},
        "report": [{"parts": [labels[n] for n in ns], "description": e["says"]} for e, ns in faults],
        "harmless_report": [{"parts": [labels[n] for n in ns], "description": e["says"]} for e, ns in harmless],
        "kept_example": {"label": labels["hipr_screw_panel_1"], "group": group_of["hipr_screw_panel_1"],
                         "out": [round(c, 9) for c in MOTIONS["hipr_screw_panel_1"]["axis"]],
                         "body": labels["body_back_panel"]},
        "labels": sorted(labels.values()),
    }
    (TASK / "solution" / "fixes.json").write_text(json.dumps(fixes, indent=1) + "\n")

    report = {"variant": VARIANT, "labels": dict(sorted(labels.items())), "input_checks_failing":
              sorted(n for n, ok in passed.items() if not ok),
              "input_groups": {g: {"pass": checks[g]["pass"], "message": checks[g]["message"]} for g in groups},
              "no_interference": checks["no_interference"]["message"]}
    (HERE / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    print("wrote", target.name, len(order), "solids")


main()
