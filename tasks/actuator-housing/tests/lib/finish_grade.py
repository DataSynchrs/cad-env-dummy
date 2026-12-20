"""Turn a verifier result into Harbor's reward, or into an infra error with no reward.

Reward rule (--reward in tests/test.sh):
  binary (default): reward = 1 if pass else 0
  score:            reward = score (0..1); a passing result always has score 1
Before the verifier runs, --check-outputs inspects every declared output: it
must be a regular file (not missing, a symlink, a directory or a device), not
empty, within the task's size limit and of the type its suffix declares. Any
failure is a graded zero with a named "outputs" check, never an infra error.

Every grade.json gets "grader_version" when /tests/GRADER_VERSION exists, so a
score can be traced to the exact grader that gave it.

A missing, unparsable or schema-invalid result, a verifier crash or timeout,
or a result with infra_error writes grade.json and exits 1 without reward.txt,
so Harbor records a verifier error instead of a reward.
"""

import argparse
import json
import math
import os
from pathlib import Path
import stat
import sys
import zipfile

HEAD = 4096


def _fcstd(path, head):
    try:
        with zipfile.ZipFile(path) as archive:
            return None if "Document.xml" in archive.namelist() else "FCStd archive has no Document.xml"
    except (zipfile.BadZipFile, OSError, ValueError):
        return "not an FCStd (zip) archive"


def _dxf(path, head):
    if head.startswith(b"AutoCAD Binary DXF"):
        return None
    lines = [line.strip() for line in head.splitlines()]
    return None if any(a == b"0" and b == b"SECTION" for a, b in zip(lines, lines[1:])) else "not a DXF file"


def _text(path, head):
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as exc:
        if exc.start < len(head) - 4:  # a multi-byte character cut at the read limit is fine
            return "not UTF-8 text"
    return None


def _stl(path, head):
    if head.lstrip().startswith(b"solid"):
        return None
    size = path.stat().st_size
    count = int.from_bytes(head[80:84], "little") if len(head) >= 84 else -1
    return None if size == 84 + 50 * count else "not an STL file"


def _prefix(magic, label):
    return lambda path, head: None if head.lstrip()[:len(magic)] == magic else f"not a {label} file"


# Declared type by suffix. Outputs with other suffixes get the file and size checks only.
TYPES = {
    ".fcstd": _fcstd, ".dxf": _dxf, ".stl": _stl,
    ".step": _prefix(b"ISO-10303-21;", "STEP"), ".stp": _prefix(b"ISO-10303-21;", "STEP"),
    ".pdf": _prefix(b"%PDF-", "PDF"), ".png": _prefix(b"\x89PNG\r\n\x1a\n", "PNG"),
    ".svg": lambda path, head: None if b"<svg" in head else "not an SVG file",
    ".txt": _text, ".csv": _text, ".md": _text, ".json": _text,
}


def output_problem(path, max_bytes):
    """Why a declared output cannot be graded, or None. Never follows a symlink."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return "missing"
    if stat.S_ISLNK(info.st_mode):
        return "is a symlink"
    if not stat.S_ISREG(info.st_mode):
        return "not a regular file"
    if info.st_size == 0:
        return "empty"
    if info.st_size > max_bytes:
        return f"{info.st_size} bytes exceeds the {max_bytes} byte limit"
    check = TYPES.get(path.suffix.lower())
    if check is None:
        return None
    with open(path, "rb") as stream:
        head = stream.read(HEAD)
    return check(path, head)


def check_outputs(root, names, max_bytes):
    return {name: problem for name in names if (problem := output_problem(Path(root) / name, max_bytes))}


def validate(grade):
    if not isinstance(grade, dict) or set(grade) != {"pass", "score", "checks", "infra_error"}:
        return "result must have exactly pass, score, checks and infra_error"
    if grade["infra_error"] is not None:
        return f"verifier reported an infrastructure error: {str(grade['infra_error'])[-2000:]}"
    if type(grade["pass"]) is not bool:
        return "pass must be a boolean"
    score = grade["score"]
    if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
        return "score must be a number between 0 and 1"
    if not isinstance(grade["checks"], dict) or any(
        not isinstance(check, dict) or type(check.get("pass")) is not bool for check in grade["checks"].values()
    ):
        return "checks must map names to objects with a boolean pass"
    if grade["pass"] and (score != 1 or not grade["checks"]):
        return "a passing result needs score 1 and at least one check"
    return None


def stamped(record, version_file):
    """The record with the grader version added, when the verifier package carries one."""
    try:
        version = Path(version_file).read_text().strip()
    except OSError:
        return record
    return {**record, "grader_version": version} if version else record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--logs", type=Path, default=Path("/logs/verifier"))
    parser.add_argument("--reward", choices=["binary", "score"], default="binary")
    parser.add_argument("--exit-code", type=int, default=0)
    parser.add_argument("--check-outputs", nargs="+", metavar="NAME",
                        help="Check these declared outputs under --workspace; exit 2 after a graded zero, 0 if all usable")
    parser.add_argument("--workspace", type=Path, default=Path("/workspace"))
    parser.add_argument("--max-bytes", type=int, default=64 << 20)
    parser.add_argument("--version-file", type=Path, default=Path("/tests/GRADER_VERSION"))
    args = parser.parse_args()
    args.logs.mkdir(parents=True, exist_ok=True)

    if args.check_outputs:
        problems = check_outputs(args.workspace, args.check_outputs, args.max_bytes)
        if not problems:
            return 0
        grade = {"pass": False, "score": 0.0, "infra_error": None,
                 "checks": {"outputs": {"pass": False, "weight": 1.0, "detail": problems}}}
        print(f"Declared outputs cannot be graded: {problems}", file=sys.stderr)
        (args.logs / "grade.json").write_text(json.dumps(stamped(grade, args.version_file), indent=2) + "\n")
        (args.logs / "reward.txt").write_text("0\n")
        return 2
    else:
        try:
            grade = json.loads(args.result.read_text())
            error = validate(grade)
        except (OSError, ValueError) as exc:
            grade, error = None, f"no readable verifier result: {exc}"
        if error is None and args.exit_code:
            error = f"verifier exited with status {args.exit_code}"
    if error:
        record = {"pass": False, "score": 0.0, "checks": (grade or {}).get("checks", {}), "infra_error": error}
        (args.logs / "grade.json").write_text(json.dumps(stamped(record, args.version_file), indent=2) + "\n")
        print(f"Verifier infrastructure error, no reward: {error}", file=sys.stderr)
        return 1
    (args.logs / "grade.json").write_text(json.dumps(stamped(grade, args.version_file), indent=2) + "\n")
    reward = (1.0 if grade["pass"] else 0.0) if args.reward == "binary" else (1.0 if grade["pass"] else float(grade["score"]))
    (args.logs / "reward.txt").write_text(f"{reward:g}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
