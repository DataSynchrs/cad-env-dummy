"""Grade the corrected actuator with the assembly grader, then score the repairs and the fault report (faultfind)."""

import json

import cadassembly as ca
import cadcheck as cc
import faultfind as ff


def grade(ctx):
    spec = ca.load_spec(ctx.reference(ca.SPEC_NAME))
    key = json.loads(ctx.reference("fault-key.json").read_text())
    doc = cc.open_document(ctx.output(spec["output"]))
    ca.grade_shapes(ctx, spec, cc.visible_shapes(doc), ca.supplied_parts(ctx, spec))
    passed = {}
    for name, check in ctx.checks.items():   # the assembly checks are reported; the score comes from faultfind
        if not check["required"]:
            passed[name] = check["pass"]
            check["weight"] = 0.0
    entries, problem = ff.read_report(cc.WORKSPACE / "faults.json")
    ff.record(ctx, key, ff.score(key, passed, entries), problem)


cc.main(grade)
