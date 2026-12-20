#!/usr/bin/env python3
"""Make this task's drawing set and the grader's expected values from housing.py (task author's tool).

    python3 tasks/actuator-housing/source/make_task.py

1. Draws the three sheets as SVG with make_drawing.py in a FreeCAD container built from environment/Dockerfile.
2. Renders them with rsvg-convert into environment/input/: one PNG per sheet and one three-page PDF.
3. Writes tests/verifier/expected.json from SPEC.
4. Fairness trace: every check the grader records must have an entry in answer-trace.json naming where in the
   drawing its values are read (sheet, view, note or table); the script stops if one is missing or empty.
"""

import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
sys.path.insert(0, str(HERE))
import housing  # noqa: E402

IMAGE = "cad-env-dummy-actuator-housing:author"
NAME = "AH-30-L"


def expected():
    s = housing.SPEC
    (fx, fz), normal, down = housing.incline_frame(s)
    return {
        **{k: s[k] for k in ("block", "boss", "groove", "thru", "boss_holes", "back_holes", "mount", "dowel",
                             "back_pocket", "island", "side_port", "sensor_holes", "front_pockets", "top_holes",
                             "keyway", "pocket_r", "tap_drill")},
        "bore": s["bore"], "pilot": s["pilot"],
        "bore_d": housing.mid(s["bore"]), "pilot_d": housing.mid(s["pilot"]), "dowel_d": housing.mid(s["dowel"]),
        "boss_angles": housing.hole_angles(s["boss_holes"]), "back_angles": housing.hole_angles(s["back_holes"]),
        "incline": {"fold": [fx, fz], "normal": list(normal), "down": list(down), "angle": s["incline"]["angle"]},
        "sensor_points": [list(p) for p in housing.sensor_points(s)],
        "top_xs": housing.top_hole_xs(s),
    }


def grader_checks():
    tree = ast.parse((TASK / "tests" / "verifier" / "grade.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "CHECKS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("grade.py has no CHECKS list")


def trace_check():
    trace = json.loads((HERE / "answer-trace.json").read_text())
    missing = [c for c in grader_checks() if not trace.get(c, {}).get("from")]
    if missing:
        raise SystemExit(f"answer-trace.json has no source for: {', '.join(missing)}")
    extra = sorted(set(trace) - set(grader_checks()) - {"_about"})
    if extra:
        raise SystemExit(f"answer-trace.json names checks the grader does not record: {', '.join(extra)}")
    print(f"answer trace: all {len(grader_checks())} graded checks have a source in the drawing")


def draw():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Path(tmp)
        for name in ("Dockerfile", "cad-run", "cad_run.py"):
            shutil.copy2(TASK / "environment" / name, ctx / name)
        (ctx / "input").mkdir()
        subprocess.run(["docker", "build", "-q", "-t", IMAGE, str(ctx)], check=True, capture_output=True)
    subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "root", "-v", f"{HERE}:/src", "-w", "/src",
                    "--entrypoint", "sh", IMAGE, "-c", "cad-run make_drawing.py"], check=True)
    out = TASK / "environment" / "input"
    out.mkdir(exist_ok=True)
    svgs = [HERE / f"{NAME}_sheet{i}.svg" for i in (1, 2, 3)]
    for i, svg in enumerate(svgs, 1):
        subprocess.run(["rsvg-convert", "-w", "4200", "-b", "white", str(svg), "-o", str(out / f"{NAME}_sheet{i}.png")], check=True)
    subprocess.run(["rsvg-convert", "-f", "pdf", "-b", "white", "-o", str(out / f"{NAME}.pdf"), *map(str, svgs)], check=True)


if __name__ == "__main__":
    trace_check()
    (TASK / "tests" / "verifier" / "expected.json").write_text(json.dumps(expected(), indent=1) + "\n")
    draw()
    print("wrote expected.json and the drawing set")
