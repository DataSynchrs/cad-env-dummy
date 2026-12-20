#!/usr/bin/env python3
"""Make this task's scan, the grader's expected values and the fairness proof (task author's tool).

    python3 tasks/housing-from-scan/source/make_task.py

1. Writes tests/verifier/expected.json from housing.py's SPEC.
2. Makes the scan with make_scan.py in a FreeCAD container built from environment/Dockerfile and copies it to
   environment/input/ (spec.txt there is written by hand and states the rules).
3. Fairness proof: runs recover.py on the scan alone (plus the spec's rules) and stops unless every graded value
   is recovered exactly and unambiguously; writes the result to source/recovery-report.json.
4. Every check the grader records must have an entry in answer-trace.json naming the recovered values and rules
   it depends on; the script stops if one is missing.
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

IMAGE = "cad-env-dummy-housing-from-scan:author"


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


def trace_check():
    tree = ast.parse((TASK / "tests" / "verifier" / "grade.py").read_text())
    checks = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                  and any(getattr(t, "id", None) == "CHECKS" for t in n.targets))
    trace = json.loads((HERE / "answer-trace.json").read_text())
    missing = [c for c in checks if not trace.get(c, {}).get("from") or (c != "handedness" and not trace[c].get("recovered"))]
    if missing:
        raise SystemExit(f"answer-trace.json has no source for: {', '.join(missing)}")
    print(f"answer trace: all {len(checks)} graded checks name the recovered values and rules they rest on")


def main():
    trace_check()
    exp = TASK / "tests" / "verifier" / "expected.json"
    exp.write_text(json.dumps(expected(), indent=1) + "\n")
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Path(tmp) / "ctx"
        ctx.mkdir()
        for name in ("Dockerfile", "cad-run", "cad_run.py"):
            shutil.copy2(TASK / "environment" / name, ctx / name)
        (ctx / "input").mkdir()
        subprocess.run(["docker", "build", "-q", "-t", IMAGE, str(ctx)], check=True, capture_output=True)
        out = Path(tmp) / "out"
        out.mkdir()
        shutil.copy2(exp, out / "expected.json")
        run = ["docker", "run", "--rm", "--network", "none", "--user", "root", "-v", f"{HERE}:/src:ro", "-v", f"{out}:/out",
               "--entrypoint", "sh", IMAGE, "-c"]
        subprocess.run(run + ["cad-run /src/make_scan.py"], check=True)
        proof = subprocess.run(run + ["python3 /src/recover.py /out/AH-30-L_scan.stl /out/expected.json /out/report.json"])
        shutil.copy2(out / "report.json", HERE / "recovery-report.json")
        if proof.returncode:
            raise SystemExit("the scan does not determine every graded value: see source/recovery-report.json")
        shutil.copy2(out / "AH-30-L_scan.stl", TASK / "environment" / "input" / "AH-30-L_scan.stl")
        shutil.copy2(HERE / "inputs" / "spec.txt", TASK / "environment" / "input" / "spec.txt")
    report = json.loads((HERE / "recovery-report.json").read_text())["values"]
    trace = json.loads((HERE / "answer-trace.json").read_text())
    unproved = sorted({k for c, t in trace.items() if c != "_about" for k in t.get("recovered", [])
                       if k not in report or report[k].get("ok") is False})
    if unproved:
        raise SystemExit(f"answer-trace.json cites values the scan does not determine: {', '.join(unproved)}")
    print("wrote expected.json and the scan; every graded value is recovered from the scan and the rules")


if __name__ == "__main__":
    main()
