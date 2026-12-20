#!/usr/bin/env python3
"""Make this task's inputs and the grader's references from joint.py (task author's tool).

    python3 tasks/leg-joint-revision/source/make_task.py

1. Runs make_inputs.py in a FreeCAD container built from environment/Dockerfile: the Rev A parts under neutral
   names at arbitrary poses, the library bearing and the standards (what the agent gets, into environment/input/),
   and the Rev A parts in the canonical frame under their roles, the library bearing and expected.json (what the
   grader compares with, into tests/).
2. Copies the change note CN-047.txt (written by hand) into environment/input/.
3. Fairness: solution/solve.py derives every graded value from the agent's inputs alone (it identifies the
   parts by their geometry); scripts/check.py proves it scores 1. Trace: every check the grader records must have an entry in answer-trace.json naming the inputs its
   expected value follows from; the script stops if one is missing or empty.
"""

import ast
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
IMAGE = "cad-env-dummy-leg-joint-revision:author"


def grader_checks():
    tree = ast.parse((TASK / "tests" / "verifier" / "grade.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "CHECKS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("grade.py has no CHECKS list")


def trace_check():
    trace = json.loads((HERE / "answer-trace.json").read_text())
    checks = grader_checks()
    missing = [c for c in checks if not trace.get(c, {}).get("from")]
    if missing:
        raise SystemExit(f"answer-trace.json has no source for: {', '.join(missing)}")
    extra = sorted(set(trace) - set(checks) - {"_about"})
    if extra:
        raise SystemExit(f"answer-trace.json names checks the grader does not record: {', '.join(extra)}")
    print(f"answer trace: all {len(checks)} graded checks have a source in the inputs")


def main():
    trace_check()
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Path(tmp) / "ctx"
        ctx.mkdir()
        for name in ("Dockerfile", "cad-run", "cad_run.py"):
            shutil.copy2(TASK / "environment" / name, ctx / name)
        (ctx / "input").mkdir()
        subprocess.run(["docker", "build", "-q", "-t", IMAGE, str(ctx)], check=True, capture_output=True)
        out = Path(tmp) / "out"
        out.mkdir()
        subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "root", "-v", f"{HERE}:/src:ro",
                        "-v", f"{out}:/out", "--entrypoint", "sh", IMAGE, "-c", "cad-run /src/make_inputs.py"], check=True)
        agent = TASK / "environment" / "input"
        grader = TASK / "tests" / "inputs" / "input"
        for d in (agent, grader):
            shutil.rmtree(d, ignore_errors=True)
        shutil.copytree(out / "agent", agent)
        grader.mkdir(parents=True)
        for sub in ("parts", "library"):
            shutil.copytree(out / "grader" / sub, grader / sub)
        shutil.copy2(out / "grader" / "expected.json", TASK / "tests" / "verifier" / "expected.json")
        shutil.copy2(HERE / "CN-047.txt", agent / "CN-047.txt")
    print("wrote the inputs, the grader's references and expected.json")


if __name__ == "__main__":
    main()
