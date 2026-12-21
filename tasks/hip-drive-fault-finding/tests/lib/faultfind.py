"""Score a fault-finding answer: an assembly given with faults, corrected by the agent, plus its fault report.

Plain Python (no FreeCAD), so it can be unit-tested anywhere. The corrected assembly is graded first by the
assembly grader (``cadassembly``), which records one check per sub-system (``groups``); this module only turns
those pass flags and the agent's report into a score. The answer key (``fault-key.json``, in the verifier only)
gives:

    {"faults":   [{"id": ..., "groups": [sub-system checks the fault breaks], "labels": [document labels]}],
     "harmless": [{"id": ..., "labels": [labels of parts placed differently, but rightly]}],
     "kept":     [checks that pass on the faulty input as given],
     "labels":   [every label in the input document],
     "repair_weight": w, "report_weight": v, "max_labels_per_entry": n}

Repairs: a fault is fixed when every one of its sub-system checks passes in the output. Every check in ``kept``
that fails in the output is a sub-system broken by the agent and cancels one fixed fault. Net repairs
``max(0, fixed - broken)`` earn ``repair_weight`` each.

Report (``faults.json``: ``{"faults": [{"parts": [labels], "description": "..."}]}``, or the bare list): an entry
names a fault when one of its labels is one of the fault's labels; each fault counts once, however many entries
name it. An entry is false when it names no fault, names a part placed differently but rightly (a harmless
difference), names a label not in the document, or lists more than ``max_labels_per_entry`` labels. Net report
credit ``max(0, named - false)`` earns ``report_weight`` each.

The score is (repair_weight * net repairs + report_weight * net named) / ((repair_weight + report_weight) * number
of faults), recorded as that many unit checks so that cadcheck's passed-weight-over-total gives it exactly.

With ``report_weight`` 0 there is no report: the score is the share of net repairs alone (a task that asks only for
the corrected assembly), and no report checks are recorded.
"""

import json
import os
from pathlib import Path
import stat

MAX_REPORT_BYTES = 1 << 20


def read_report(path):
    """(entries, problem): the report's entries, or [] and why it could not be read. Never raises."""
    path = Path(path)
    try:
        info = os.lstat(path)
    except OSError:
        return [], "no faults.json"
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return [], "faults.json is not a regular file"
    if info.st_size > MAX_REPORT_BYTES:
        return [], "faults.json is too large"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [], f"faults.json is not readable JSON: {exc}"[:200]
    return parse_report(data)


def parse_report(data):
    """(entries, problem): each entry as a list of labels (None for an entry that is malformed)."""
    if isinstance(data, dict):
        data = data.get("faults")
    if not isinstance(data, list):
        return [], "faults.json must hold a list of faults (or {\"faults\": [...]})"
    entries = []
    for item in data:
        parts = item.get("parts") if isinstance(item, dict) else None
        if isinstance(parts, str):
            parts = [parts]
        if not isinstance(parts, list) or not parts or not all(isinstance(p, str) for p in parts):
            entries.append(None)
        else:
            entries.append([p.strip() for p in parts])
    return entries, None


def score(key, passed, entries):
    """Everything the score is made of. ``passed`` maps check names to pass flags (from the assembly grader)."""
    faults = key["faults"]
    fixed = [f["id"] for f in faults if all(passed.get(g, False) for g in f["groups"])]
    broken = [c for c in key["kept"] if not passed.get(c, False)]
    harmless = {label: h["id"] for h in key["harmless"] for label in h["labels"]}
    known = set(key["labels"])
    most = key.get("max_labels_per_entry", 4)
    named, false = [], []
    for k, labels in enumerate(entries):
        if labels is None:
            false.append({"entry": k, "why": "no list of part labels"})
            continue
        if len(labels) > most:
            false.append({"entry": k, "why": f"more than {most} parts"})
            continue
        unknown = [x for x in labels if x not in known]
        if unknown:
            false.append({"entry": k, "why": f"not in the document: {', '.join(unknown)}"[:200]})
            continue
        right = [x for x in labels if x in harmless]
        if right:
            false.append({"entry": k, "why": f"placed differently but rightly: {', '.join(right)}"})
            continue
        hits = [f["id"] for f in faults if set(f["labels"]) & set(labels)]
        if not hits:
            false.append({"entry": k, "why": f"no fault at {', '.join(labels)}"[:200]})
            continue
        new = [h for h in hits if h not in named]
        if new:
            named.append(new[0])
    n = len(faults)
    repairs = max(0, len(fixed) - len(broken))
    reported = max(0, len(named) - len(false))
    rw, vw = key["repair_weight"], key["report_weight"]
    return {"faults": n, "fixed": fixed, "broken": broken, "repairs": repairs,
            "named": named, "false": false, "reported": reported,
            "score": (rw * repairs + vw * reported) / ((rw + vw) * n)}


def record(ctx, key, result, problem=None):
    """Record the result as checks: informative ones of weight 0, then unit checks that carry the score."""
    for f in key["faults"]:
        ok = f["id"] in result["fixed"]
        ctx.check(f"fault_{f['id']}", ok, weight=0.0, measured={"fixed": ok}, expected={"pass": f["groups"]},
                  message=("fixed: " if ok else "not fixed: ") + ", ".join(f["groups"]))
    ctx.check("correct_parts_kept", not result["broken"], weight=0.0, measured={"broken": result["broken"]},
              expected={"pass": "every check that passed on the input"},
              message=("nothing that was right is broken" if not result["broken"]
                       else "right in the input, wrong now: " + ", ".join(result["broken"])))
    if not key["report_weight"]:
        for k in range(1, result["faults"] + 1):
            ctx.check(f"repair_{k}", k <= result["repairs"], weight=key["repair_weight"],
                      measured={"net_repairs": result["repairs"]}, expected={"at_least": k},
                      message=f"net repairs {result['repairs']}: {len(result['fixed'])} fixed, "
                              f"{len(result['broken'])} broken")
        return
    complete = len(result["named"]) == result["faults"] and not result["false"]
    ctx.check("fault_report", complete, weight=0.0,
              measured={"named": result["named"], "false": result["false"], **({"problem": problem} if problem else {})},
              expected={"faults": result["faults"], "false": 0},
              message=f"{len(result['named'])} of {result['faults']} faults named, {len(result['false'])} false"
              + (f" ({problem})" if problem else ""))
    for k in range(1, result["faults"] + 1):
        ctx.check(f"repair_{k}", k <= result["repairs"], weight=key["repair_weight"],
                  measured={"net_repairs": result["repairs"]}, expected={"at_least": k},
                  message=f"net repairs {result['repairs']}: {len(result['fixed'])} fixed, "
                          f"{len(result['broken'])} broken")
    for k in range(1, result["faults"] + 1):
        ctx.check(f"report_{k}", k <= result["reported"], weight=key["report_weight"],
                  measured={"net_named": result["reported"]}, expected={"at_least": k},
                  message=f"net report {result['reported']}: {len(result['named'])} named, "
                          f"{len(result['false'])} false")
