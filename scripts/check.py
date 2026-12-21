#!/usr/bin/env python3
"""Check every task end to end in Docker, without Harbor and without any model.

For each task under tasks/ (or the ones named on the command line) this script:

1. builds the agent image from tasks/<id>/environment/ and the verifier image from tasks/<id>/tests/;
2. checks that the agent image holds no grader, reference or solution files;
3. runs these cases, each in a fresh agent container with networking off, then copies only the files
   listed in task.toml `artifacts` into a fresh verifier container (also offline) and runs tests/test.sh:
     oracle          solution/solve.sh                must score 1
     nothing         the agent does nothing           must score 0
     fail-*.py       wrong answers in cases/          must not pass (score below 1)
     pass-*.py       other correct answers in cases/  must score 1
   a case that sets EXPECT_SCORE = x at the start of a line must also score exactly x (partial credit);
4. prints one line per case and a sha256 checksum of each task's files.

Cases run in parallel, sized from `docker info`: about one container per CPU, fewer if memory is short.
Exit status 0 only when every case behaves as expected.

Usage: python3 scripts/check.py [task ...] [--jobs N] [--clean]
"""

import argparse
import concurrent.futures as futures
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "tasks"
PREFIX = "cad-env-dummy"
CASE_TIMEOUT = 1800
GB = 1 << 30


def run(cmd, timeout=None, check=True, **kwargs):
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kwargs)
    if check and result.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd))} failed ({result.returncode}):\n{result.stderr[-3000:]}")
    return result


# A headless FreeCAD case uses well under this much memory; task.toml's memory_mb is only a cap.
CASE_MEMORY = 1.5 * GB


def capacity():
    """Parallel containers: one per CPU, fewer if memory cannot give each CASE_MEMORY."""
    info = json.loads(run(["docker", "info", "--format", "{{json .}}"]).stdout)
    cpus, memory = info["NCPU"], info["MemTotal"]
    return max(1, min(cpus, int(memory // CASE_MEMORY))), cpus, memory


def checksum(task):
    digest = hashlib.sha256()
    for path in sorted(p for p in task.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        digest.update(f"{path.relative_to(task).as_posix()}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def images(task):
    return f"{PREFIX}-{task.name}:agent", f"{PREFIX}-{task.name}:verifier"


def build(task):
    agent, verifier = images(task)
    start = time.monotonic()
    run(["docker", "build", "-q", "-t", agent, str(task / "environment")], timeout=3600)
    run(["docker", "build", "-q", "-t", verifier, str(task / "tests")], timeout=3600)
    return time.monotonic() - start


def isolation(task):
    """The agent image must not contain the grader, its references or the solution."""
    agent, _ = images(task)
    inputs = {p.name for p in (task / "environment").rglob("*") if p.is_file()}
    names = sorted(({p.name for p in (task / "tests").rglob("*") if p.is_file()}
                    | {p.name for p in (task / "solution").rglob("*") if p.is_file()}) - inputs)
    probe = ("test ! -e /tests && test ! -e /solution && "
             "! find / -xdev -type f \\( " + " -o ".join(f"-name '{n}'" for n in names)
             + " \\) -print -quit 2>/dev/null | grep -q .")
    result = run(["docker", "run", "--rm", "--network", "none", "--entrypoint", "sh", agent, "-c", probe], check=False)
    return result.returncode == 0


def agent_command(case):
    if case == "oracle":
        return ["bash", "/solution/solve.sh"]
    if case == "nothing":
        return ["true"]
    # FreeCAD tasks run a case with cad-run; tasks without FreeCAD (board-netlist) with plain Python.
    return ["sh", "-c", 'if command -v cad-run >/dev/null; then exec cad-run "$0"; else exec python3 "$0"; fi',
            f"/cases/{case}.py"]


def run_case(task, config, case, work):
    """Run one case as Harbor would: answer in one container, grade the artifacts in a fresh one."""
    agent, verifier = images(task)
    out = work / case
    (out / "artifacts").mkdir(parents=True)
    (out / "logs").mkdir()
    name = f"{PREFIX}-{task.name}-{case}-{out.parent.name}"[:120]
    run(["docker", "rm", "-f", name, name + "-v"], check=False)
    try:
        run(["docker", "create", "--name", name, "--network", "none", "--user", "cad",
             "--cpus", str(config["environment"]["cpus"]), "--memory", f"{config['environment']['memory_mb']}m",
             "-v", f"{task / 'solution'}:/solution:ro", "-v", f"{task / 'cases'}:/cases:ro",
             agent, *agent_command(case)])
        answer = run(["docker", "start", "-a", name], timeout=CASE_TIMEOUT, check=False)
        (out / "agent.log").write_text(answer.stdout + answer.stderr)
        for path in config["artifacts"]:
            run(["docker", "cp", f"{name}:{path}", str(out / "artifacts")], check=False)
    finally:
        run(["docker", "rm", "-f", name], check=False)
    vname = name + "-v"
    try:
        run(["docker", "create", "--name", vname, "--network", "none", "--user", "root",
             "-v", f"{out / 'logs'}:/logs/verifier", verifier, "bash", "/tests/test.sh"])
        for item in (out / "artifacts").iterdir():
            run(["docker", "cp", str(item), f"{vname}:/workspace/{item.name}"])
        grade = run(["docker", "start", "-a", vname], timeout=CASE_TIMEOUT, check=False)
        (out / "verifier.log").write_text(grade.stdout + grade.stderr)
    finally:
        run(["docker", "rm", "-f", vname], check=False)
    reward_file, grade_file = out / "logs" / "reward.txt", out / "logs" / "grade.json"
    reward = float(reward_file.read_text()) if reward_file.is_file() else None
    record = json.loads(grade_file.read_text()) if grade_file.is_file() else {}
    failed = sorted(n for n, c in record.get("checks", {}).items() if not c["pass"])
    return reward, record.get("pass"), failed, record.get("infra_error")


def expected_score(task, case):
    """The score a case declares with a line ``EXPECT_SCORE = x``, or None."""
    path = task / "cases" / f"{case}.py"
    found = re.search(r"^EXPECT_SCORE\s*=\s*([0-9.]+)\s*$", path.read_text(), re.M) if path.is_file() else None
    return float(found.group(1)) if found else None


def expected_ok(case, reward, passed, expect=None):
    if reward is None:
        return False
    if expect is not None and abs(reward - expect) > 1e-6:
        return False
    if case == "oracle" or case.startswith("pass-"):
        return passed is True and reward == 1.0
    if case == "nothing":
        return reward == 0.0
    return passed is False and reward < 1.0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tasks", nargs="*", help="task folder names (default: all)")
    parser.add_argument("--jobs", type=int, help="parallel containers (default: from docker info)")
    parser.add_argument("--clean", action="store_true", help="remove the images this script built when done")
    args = parser.parse_args()

    tasks = [TASKS / t for t in args.tasks] if args.tasks else sorted(p for p in TASKS.iterdir() if (p / "task.toml").is_file() and not (p / "wrong").is_dir())
    configs = {t: tomllib.loads((t / "task.toml").read_text()) for t in tasks}
    jobs, cpus, memory = capacity()
    jobs = args.jobs or jobs
    print(f"docker: {cpus} CPUs, {memory / GB:.1f} GB -> {jobs} parallel containers")

    with futures.ThreadPoolExecutor(jobs) as pool:
        built = dict(zip(tasks, pool.map(build, tasks)))
    for task, seconds in built.items():
        print(f"built {task.name} in {seconds:.0f} s")

    cases = []
    for task in tasks:
        extra = sorted(p.stem for p in (task / "cases").glob("*.py")) if (task / "cases").is_dir() else []
        cases += [(task, case) for case in ["oracle", "nothing", *extra]]

    ok = True
    with tempfile.TemporaryDirectory(prefix="cad-check-") as tmp, futures.ThreadPoolExecutor(jobs) as pool:
        work = Path(tmp)
        isolated = dict(zip(tasks, pool.map(isolation, tasks)))
        jobs_ = {pool.submit(run_case, task, configs[task], case, work / task.name): (task, case) for task, case in cases}
        results = {}
        for job in futures.as_completed(jobs_):
            task, case = jobs_[job]
            try:
                results[(task, case)] = job.result()
            except Exception as exc:  # report and carry on
                results[(task, case)] = (None, None, [], f"{type(exc).__name__}: {exc}")
        for task in tasks:
            line_ok = isolated[task]
            ok &= line_ok
            print(f"{task.name:32} {'isolation':28} {'agent image has no grader/solution files':40} {'ok' if line_ok else 'FAIL'}")
            for t, case in cases:
                if t != task:
                    continue
                reward, passed, failed, infra = results[(task, case)]
                expect = expected_score(task, case)
                good = expected_ok(case, reward, passed, expect) and not infra
                ok &= good
                want = ("score 1" if case == "oracle" or case.startswith("pass-") else
                        "score 0" if case == "nothing" else "not pass") + (f" ={expect:g}" if expect is not None else "")
                detail = f"reward={reward}" + (f" failed={','.join(failed)}" if failed else "") + (f" infra={infra[:200]}" if infra else "")
                print(f"{task.name:32} {case:28} {want:10} {detail[:200]:150} {'ok' if good else 'FAIL'}")
            print(f"{task.name:32} {'checksum':28} sha256 {checksum(task)}")

    if args.clean:
        for task in tasks:
            run(["docker", "rmi", "-f", *images(task)], check=False)
    print("ALL OK" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
