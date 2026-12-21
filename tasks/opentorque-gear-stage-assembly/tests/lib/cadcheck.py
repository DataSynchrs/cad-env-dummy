"""Shared helpers for task verifiers. Packaged into every verifier at /tests/lib.

A verifier entry defines ``grade(ctx)`` and calls ``main(grade)``; each task's
tests/verifier/grade.py is a worked example.

Result model. Every check has a name, pass/fail, measured and expected values,
a short message and a kind:

- ``required``: a hard gate. Any failure makes the result fail (reward 0 in
  binary mode) and caps the score at ``required_cap`` (default 0) in score
  mode. ``ctx.require`` records one and stops grading when it fails;
  ``required=True`` on any check records one and carries on.
- ``scored`` (default): weighted; ``score`` is the passed weight over the total
  scored weight (1 when every check is required and passes).

``pass`` needs at least one check and every check passing. A candidate that is
missing, malformed, empty or not the right kind of geometry is a failed check
(``CandidateError`` becomes a failed required ``candidate`` check); library
checks turn geometry-kernel errors on candidate shapes into failed checks.
``infra_error`` is reserved for the checker itself failing: any other
exception, which never produces a reward.

Result written to $CAD_GRADE_PATH and printed as one ``GRADE {json}`` line:
    {"pass": bool, "score": 0..1, "infra_error": null | str,
     "checks": {name: {"pass", "required", "weight", "measured", "expected", "message", "detail"}}}

Checks work on the resulting shape, not on one particular feature tree.
FreeCAD (``FreeCAD``, ``Part``) is imported lazily where needed; the DXF
reader and the comparison logic are plain Python.
"""

from contextlib import contextmanager
from itertools import combinations
import json
import math
import os
from pathlib import Path
import re
import traceback

import FreeCAD as App

MAX_CANDIDATE_BYTES = 256 * 1024 * 1024
TESTS = Path(os.environ.get("CAD_TESTS", "/tests"))
WORKSPACE = Path(os.environ.get("CAD_WORKSPACE", "/workspace"))
DEFAULT_REQUIRED_CAP = 0.0


class CandidateError(Exception):
    """The submitted artifact is missing or unusable. Graded as a failure."""


class Stop(Exception):
    """A required check failed. Grading ends with the checks recorded so far."""


# --------------------------------------------------------------------------- result model


def _plain(value, digits=6):
    """JSON-friendly copy of a measured or expected value (vectors, tuples, floats rounded)."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return round(value, digits) if math.isfinite(value) else str(value)
    if isinstance(value, dict):
        return {str(k): _plain(v, digits) for k, v in value.items()}
    if hasattr(value, "x") and hasattr(value, "y") and hasattr(value, "z"):
        return [_plain(float(value.x), digits), _plain(float(value.y), digits), _plain(float(value.z), digits)]
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [_plain(v, digits) for v in value]
        return sorted(items, key=repr) if isinstance(value, (set, frozenset)) else items
    return str(value)


def within(measured, expected, tol=1e-6, rel=0.0):
    """True when measured equals expected within ``tol`` (absolute) or ``rel`` (fraction).

    Numbers compare with tolerance; sequences element by element (same length);
    dicts key by key (same keys); anything else by equality. ``None`` measured
    never matches a non-None expected value.
    """
    if isinstance(expected, dict):
        return isinstance(measured, dict) and set(measured) == set(expected) and all(
            within(measured[k], v, tol, rel) for k, v in expected.items())
    if isinstance(expected, (list, tuple)):
        return (isinstance(measured, (list, tuple)) and len(measured) == len(expected)
                and all(within(m, e, tol, rel) for m, e in zip(measured, expected)))
    if isinstance(expected, bool) or isinstance(measured, bool):
        return measured is expected
    if isinstance(expected, (int, float)):
        if not isinstance(measured, (int, float)) or not math.isfinite(measured):
            return False
        return abs(measured - expected) <= max(tol, abs(expected) * rel) + 1e-12
    return measured == expected


class Context:
    def __init__(self, required_cap=DEFAULT_REQUIRED_CAP):
        self.checks = {}
        self.outputs = json.loads(os.environ.get("CAD_OUTPUTS", "[]"))
        self.required_cap = required_cap

    def output(self, name):
        """Path of a declared output, validated as a regular, bounded file."""
        if name not in self.outputs:
            raise ValueError(f"{name} is not a declared output")
        return candidate_file(WORKSPACE / name)

    @staticmethod
    def reference(name):
        """Private reference file shipped in the task's verifier folder."""
        return TESTS / "verifier" / name

    @staticmethod
    def input(target):
        """Agent input asset handed to the verifier through verifier.inputs."""
        return TESTS / "inputs" / target

    def check(self, name, passed, detail=None, *, weight=1.0, required=False,
              measured=None, expected=None, message=None):
        """Record one check and return whether it passed."""
        if name in self.checks:
            raise ValueError(f"Duplicate check name {name}")
        if weight < 0:
            raise ValueError(f"Negative weight for {name}")
        passed = bool(passed)
        if message is None:
            message = "ok" if passed else "failed"
        self.checks[name] = {"pass": passed, "required": bool(required), "weight": float(weight),
                             "measured": _plain(measured), "expected": _plain(expected),
                             "message": str(message)[:500], "detail": _plain(detail)}
        return passed

    def require(self, name, passed, detail=None, **kwargs):
        """Record a required check; stop grading if it failed."""
        kwargs["required"] = True
        if not self.check(name, passed, detail, **kwargs):
            raise Stop(name)
        return True

    def measure(self, name, measured, expected, tol=1e-6, *, rel=0.0, required=False, weight=1.0, message=None):
        """Record a named measurement compared with ``expected`` within ``tol`` (or ``rel``)."""
        ok = within(measured, expected, tol, rel)
        if message is None:
            bound = f"± {tol:g}" + (f" or {rel:g} relative" if rel else "")
            message = f"measured {_short(measured)}, expected {_short(expected)} {bound}"
        return self.check(name, ok, weight=weight, required=required, measured=measured,
                          expected={"value": expected, "tol": tol, **({"rel": rel} if rel else {})}, message=message)

    def failed_required(self):
        return sorted(n for n, c in self.checks.items() if c["required"] and not c["pass"])

    def gate(self):
        """Stop grading here if any required check has failed (skip checks that would be meaningless)."""
        if self.failed_required():
            raise Stop(self.failed_required()[0])


def _short(value):
    text = json.dumps(_plain(value, 4), default=str)
    return text if len(text) <= 120 else text[:117] + "..."


def candidate_file(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise CandidateError(f"Missing or non-regular candidate file: {path.name}")
    if path.stat().st_size > MAX_CANDIDATE_BYTES:
        raise CandidateError(f"Candidate exceeds {MAX_CANDIDATE_BYTES} bytes: {path.name}")
    return path


def result(ctx, infra_error=None, gated=False):
    checks = ctx.checks
    scored = [c for c in checks.values() if not c["required"]]
    total = sum(c["weight"] for c in scored)
    score = sum(c["weight"] for c in scored if c["pass"]) / total if total else (1.0 if checks else 0.0)
    if gated or ctx.failed_required():
        score = min(score, ctx.required_cap)
    passed = bool(checks) and all(c["pass"] for c in checks.values()) and infra_error is None
    if passed:
        score = 1.0
    return {"pass": passed, "score": 0.0 if infra_error else round(score, 6),
            "checks": checks, "infra_error": infra_error}


def write_result(grade):
    text = json.dumps(grade, default=str)
    target = os.environ.get("CAD_GRADE_PATH")
    if target:
        Path(target).write_text(text + "\n")
    print("GRADE " + text, flush=True)


def evaluate(grade, required_cap=DEFAULT_REQUIRED_CAP):
    ctx = Context(required_cap)
    try:
        grade(ctx)
        return result(ctx)
    except CandidateError as error:
        ctx.checks.pop("candidate", None)
        ctx.check("candidate", False, required=True, message=str(error))
        return result(ctx, gated=True)
    except Stop:
        return result(ctx, gated=True)
    except Exception:
        return result(ctx, infra_error=traceback.format_exc()[-4000:])


def main(grade, required_cap=DEFAULT_REQUIRED_CAP):
    """Run grade(ctx) once and write the result. Works headless and in the GUI."""
    if App.GuiUp:
        from PySide import QtCore

        def run():
            write_result(evaluate(grade, required_cap))
            os._exit(0)

        QtCore.QTimer.singleShot(0, run)
    else:
        write_result(evaluate(grade, required_cap))


# --------------------------------------------------------------------------- documents and shapes

# Construction helpers that are never part of the result.
HELPER_TYPES = ("App::Origin", "App::Line", "App::Plane", "App::Point", "Part::Datum", "PartDesign::Plane",
                "PartDesign::Line", "PartDesign::Point", "PartDesign::CoordinateSystem", "PartDesign::ShapeBinder",
                "PartDesign::SubShapeBinder", "Spreadsheet::Sheet")


def _kernel(action, *args):
    """Run a geometry-kernel call on candidate data; return (value, None) or (None, error text)."""
    try:
        return action(*args), None
    except Exception as error:  # OCC errors surface as RuntimeError, ValueError or Part.OCCError
        return None, f"{type(error).__name__}: {str(error).strip()[:300] or 'geometry kernel error'}"


def open_document(path):
    """Open an FCStd candidate and recompute it, or raise CandidateError."""
    path = candidate_file(path)
    with path.open("rb") as stream:
        if stream.read(4) != b"PK\x03\x04":
            raise CandidateError(f"Not an FCStd archive: {path.name}")
    try:
        doc = App.openDocument(str(path))
    except Exception as error:
        raise CandidateError(f"FreeCAD could not open {path.name}: {error}") from error
    _kernel(doc.recompute)
    return doc


def open_input(path):
    """Open a trusted FCStd input (start model, reference). Failure is an infrastructure error."""
    doc = App.openDocument(str(path))
    doc.recompute()
    return doc


def read_shape(path):
    """Read a STEP, IGES or BREP candidate as one shape, or raise CandidateError."""
    import Part

    path = candidate_file(path)
    shape, error = _kernel(Part.read, str(path))
    if error:
        raise CandidateError(f"Could not read {path.name}: {error}")
    return shape


def invalid_objects(doc):
    return sorted(obj.Name for obj in doc.Objects if "Invalid" in obj.State)


def _visible(obj):
    return bool(getattr(obj, "Visibility", True))


def result_objects(doc):
    """Visible top-level objects that make up the result, whatever feature tree built them.

    App::Part containers, Bodies and Links count as one object each (with their
    placement); plain groups are opened; datums, origins and spreadsheets are skipped.
    """
    found = []

    def visit(objects):
        for obj in objects:
            if not _visible(obj) or obj.TypeId.startswith(HELPER_TYPES):
                continue
            if obj.TypeId == "App::DocumentObjectGroup":
                visit(obj.Group)
            elif hasattr(obj, "Shape") or obj.TypeId in {"App::Part", "App::Link"}:
                found.append(obj)

    visit(doc.RootObjects)
    return found


def result_shape(doc):
    """The resulting shape of a document: its visible top-level shapes, compounded if several.

    Returns a null shape when there is nothing to grade. Never raises on bad geometry.
    """
    import Part

    shapes = []
    for obj in result_objects(doc):
        shape, _ = _kernel(Part.getShape, obj)
        if shape is not None and not shape.isNull():
            shapes.append(shape)
    if not shapes:
        return Part.Shape()
    return shapes[0] if len(shapes) == 1 else Part.makeCompound(shapes)


def visible_shapes(doc):
    """Shapes of visible top-level objects with non-null geometry."""
    import Part

    shapes = [_kernel(Part.getShape, obj)[0] for obj in result_objects(doc)]
    return [s for s in shapes if s is not None and not s.isNull()]


def _leaves(shape):
    if shape.ShapeType == "Compound":
        for child in shape.childShapes():
            yield from _leaves(child)
    else:
        yield shape


def shape_report(shape):
    """Validity facts of a candidate shape. Pure measurement; never raises."""
    if shape is None or shape.isNull():
        return {"null": True, "valid": False, "solids": 0, "loose": {}, "open_shells": 0,
                "self_intersection": None, "volume": 0.0, "problems": ["null or empty shape"]}
    problems, loose, open_shells, solids = [], {}, 0, 0
    leaves, error = _kernel(lambda: list(_leaves(shape)))
    for leaf in leaves or []:
        if leaf.ShapeType == "Solid":
            solids += 1
            open_shells += sum(1 for s in leaf.Shells if not s.isClosed())
        elif leaf.ShapeType == "CompSolid":
            solids += len(leaf.Solids)
        else:
            loose[leaf.ShapeType] = loose.get(leaf.ShapeType, 0) + 1
    valid, error = _kernel(shape.isValid)
    if error or not valid:
        problems.append("shape is not valid" + (f" ({error})" if error else ""))
    intersection = _full_check(shape)
    inconclusive = None
    if intersection and _bop_aborted(intersection):
        # The self-intersection pass aborted without reporting any defect (seen on solids
        # with Bezier faces).
        inconclusive = "inconclusive: kernel aborted, plain validity checks used"
    elif intersection and _bop_curve_on_surface(intersection):
        # Only edges whose curve on a face strays from the 3D curve by more than the edge's own
        # (tiny) tolerance, as on approximated intersection curves. Run the full check again
        # with edge tolerances raised to CURVE_ON_SURFACE_TOL: a real defect still shows.
        recheck = _recheck_at_tolerance(shape, CURVE_ON_SURFACE_TOL)
        if recheck is None or _bop_aborted(recheck):
            inconclusive = (f"inconclusive: curve-on-surface deviations only, clean with edge tolerance "
                            f"{CURVE_ON_SURFACE_TOL:g} mm; plain validity checks used")
        else:
            intersection = f"{recheck} (edge tolerance raised to {CURVE_ON_SURFACE_TOL:g} mm)"
    if inconclusive:
        # Fall back to the plain topology and geometry check. Overlapping solids, which the
        # full check would have reported, are measured directly.
        _, plain = _kernel(shape.check, False)
        if plain:
            problems.append("shape check: " + plain.replace("\n", "; ")[:200])
        for first, second in combinations(shape.Solids, 2):
            common, error = _kernel(lambda: first.common(second).Volume)
            if error or common > 1e-6:
                problems.append("solids overlap" + (f" ({error})" if error else ""))
                break
    elif intersection:
        problems.append("BOP check: " + intersection.replace("\n", "; ")[:200])
    volume, error = _kernel(lambda: shape.Volume)
    if error:
        problems.append("no volume: " + error)
    if loose:
        problems.append(f"loose geometry outside solids: {loose}")
    if open_shells:
        problems.append(f"{open_shells} open shell(s)")
    if solids and any((s.Volume or 0) <= 0 for s in shape.Solids):
        problems.append("a solid has no positive volume")
    report = {"null": False, "valid": not problems, "solids": solids, "loose": loose, "open_shells": open_shells,
              "self_intersection": intersection and intersection[:2000], "volume": volume or 0.0, "problems": problems}
    if inconclusive:
        report["self_intersection_check"] = inconclusive
    return report


# Edge tolerance (mm) at which a shape whose full check reports only curve-on-surface faults
# is checked again. Far below grading tolerances; a self-intersection is not hidden by it.
CURVE_ON_SURFACE_TOL = 1e-3


def _bop_faults(error):
    """Fault names in a ``shape.check(True)`` error ("BOPAlgo SelfIntersect", "BOPAlgo_InvalidCurveOnSurface")."""
    return re.findall(r"Error in \w+: BOPAlgo[ _](\w+)", error or "")


def _bop_aborted(error):
    """True when a ``shape.check(True)`` error lists only OperationAborted faults, no real defect."""
    faults = _bop_faults(error)
    return bool(faults) and all(fault == "OperationAborted" for fault in faults)


def _bop_curve_on_surface(error):
    """True when a ``shape.check(True)`` error lists curve-on-surface faults and nothing else
    but aborts: a tolerance complaint to re-check, not a defect by itself."""
    faults = _bop_faults(error)
    return "InvalidCurveOnSurface" in faults and set(faults) <= {"InvalidCurveOnSurface", "OperationAborted"}


def _recheck_at_tolerance(shape, tolerance):
    """``check(True)`` on a copy whose sub-shape tolerances are raised to at least ``tolerance``.

    Returns the error text, or None when the copy is clean. The shape itself is not changed.
    """
    copy, error = _kernel(shape.copy)
    if error is None:
        _, error = _kernel(copy.limitTolerance, tolerance)
    return error or _full_check(copy)


def _full_check(shape):
    """Untruncated error text of ``shape.check(True)``, or None when clean (classified by fault name)."""
    try:
        shape.check(True)
    except Exception as error:  # OCC reports faults as ValueError; kernel failures as other errors
        return f"{type(error).__name__}: {str(error).strip() or 'geometry kernel error'}"
    return None


def solid_checks(ctx, shape, *, solids=1, prefix="", required=True, weight=1.0):
    """Record ``valid_shape`` (closed, valid, no self-intersection, no loose faces or wires)
    and ``solid_count`` (exactly ``solids`` solids). Returns True when both pass."""
    report = shape_report(shape)
    measured = {k: report[k] for k in ("null", "loose", "open_shells", "volume", "self_intersection_check")
                if k in report}
    note = f"; self-intersection check {report['self_intersection_check']}" if "self_intersection_check" in report else ""
    ok_valid = ctx.check(prefix + "valid_shape", report["valid"], weight=weight, required=required,
                         measured=measured, expected="closed valid solid geometry, nothing loose",
                         message=("; ".join(report["problems"]) or "valid closed solid geometry") + note)
    ok_count = ctx.check(prefix + "solid_count", report["solids"] == solids, weight=weight, required=required,
                         measured=report["solids"], expected=solids,
                         message=f"{report['solids']} solid(s), expected {solids}")
    return ok_valid and ok_count


def single_solid(ctx, doc, name="one_valid_solid"):
    """Require exactly one valid visible solid; return the result shape (stops grading otherwise)."""
    shape = result_shape(doc)
    report = shape_report(shape)
    invalid = invalid_objects(doc)
    ok = report["valid"] and report["solids"] == 1 and not invalid
    ctx.require(name, ok, measured={"solids": report["solids"], "invalid_objects": invalid, "loose": report["loose"]},
                expected={"solids": 1, "invalid_objects": []},
                message="; ".join(report["problems"] + ([f"invalid objects {invalid}"] if invalid else []))
                or "one valid solid")
    return shape


def _centre_of_mass(shape):
    total = sum(s.Volume for s in shape.Solids)
    if total <= 0:
        raise ValueError("no solid volume")
    point = App.Vector()
    for s in shape.Solids:
        point += s.CenterOfMass * (s.Volume / total)
    return point


def volume_difference(candidate, reference, tolerance=0.01, *, excess_tolerance=None):
    """Missing (reference minus candidate) and excess (candidate minus reference) volume in mm^3.

    Pure measurement for use inside other checks; never raises on bad geometry.
    """
    excess_tolerance = tolerance if excess_tolerance is None else excess_tolerance
    out = {"pass": False, "missing_mm3": None, "excess_mm3": None,
           "tolerance_mm3": {"missing": tolerance, "excess": excess_tolerance}, "error": None}
    if candidate is None or candidate.isNull() or not candidate.Solids:
        out["error"] = "candidate has no solid"
        return out
    missing, error = _kernel(lambda: reference.cut(candidate).Volume)
    excess, error2 = _kernel(lambda: candidate.cut(reference).Volume)
    out.update(missing_mm3=missing, excess_mm3=excess, error=error or error2)
    out["pass"] = out["error"] is None and missing <= tolerance and excess <= excess_tolerance
    return out


def compare_to_reference(ctx, shape, reference, *, tol=0.01, rel=0.0, excess_tol=None, name="geometry",
                         required=True, weight=1.0, max_offset=None, rotations=None, align=False):
    """Compare a candidate shape with a reference solid by two Boolean differences.

    Records ``<name>_missing`` (reference material absent from the candidate) and
    ``<name>_excess`` (candidate material outside the reference), each within its
    own tolerance in mm^3: ``tol`` (and ``excess_tol``, default ``tol``) or ``rel``
    times the reference volume, whichever is larger. A wrong shape with the right
    volume fails. With ``max_offset`` (mm) the candidate may sit anywhere within
    that distance of the reference: it is moved centre of mass onto centre of mass
    (and turned by each of ``rotations``, App.Rotation objects about its centre,
    keeping the best) before comparing, and ``<name>_placement`` records the offset.

    With ``align=True`` (for tasks that fix neither placement nor orientation) the
    candidate is first brought onto the reference by a rigid transform found by
    ``align_to_reference`` (centre of mass and principal axes, never a reflection),
    and ``<name>_alignment`` records the transform. It fails when no transform is
    found or when the candidate matches only as a mirror image.
    """
    if align and max_offset is not None:
        raise ValueError("align and max_offset are alternatives")
    ref_volume = reference.Volume
    limits = {"missing": max(tol, rel * ref_volume),
              "excess": max(tol if excess_tol is None else excess_tol, rel * ref_volume)}
    candidate, placement, alignment = shape, None, None
    report = shape_report(shape)
    usable = not report["null"] and report["solids"] > 0
    if usable and max_offset is not None:
        candidate, placement = _align(shape, reference, rotations)
    if usable and align:
        candidate, alignment = align_to_reference(shape, reference, limits["missing"] + limits["excess"])
    diff = volume_difference(candidate, reference, limits["missing"], excess_tolerance=limits["excess"]) \
        if usable and candidate is not None else {"missing_mm3": None, "excess_mm3": None,
                                                   "error": "candidate has no solid to compare"}
    note = f" ({diff['error']})" if diff.get("error") else ""
    results = []
    for side, key in (("missing", "missing_mm3"), ("excess", "excess_mm3")):
        value = diff[key]
        ok = value is not None and not diff.get("error") and value <= limits[side]
        text = (f"{side} volume {value:.4g} mm^3, limit {limits[side]:g}" if value is not None
                else f"{side} volume not measurable") + note
        results.append(ctx.check(f"{name}_{side}", ok, weight=weight, required=required, measured=value,
                                 expected={"max_mm3": limits[side]}, message=text))
    if max_offset is not None:
        offset = placement["offset"] if placement else None
        results.append(ctx.check(f"{name}_placement", offset is not None and offset <= max_offset, weight=weight,
                                 required=required, measured=placement, expected={"max_offset": max_offset},
                                 message=f"moved {offset if offset is None else round(offset, 4)} mm to align, "
                                         f"limit {max_offset}"))
    if align:
        found = bool(alignment) and alignment.get("matrix") is not None
        mirror = bool(alignment) and alignment.get("mirror_only")
        if not found:
            text = "no rigid transform found" + (f" ({alignment['error']})" if alignment and alignment.get("error")
                                                 else "")
        elif mirror:
            text = (f"matches only as a mirror image (mirrored mismatch {alignment['mirror_mismatch_mm3']:.4g} mm^3, "
                    f"best rotation {alignment['mismatch_mm3']:.4g} mm^3); reflections are not accepted")
        else:
            text = (f"aligned by a {alignment['rotation_deg']:.4g} deg rotation and a "
                    f"{alignment['translation_length_mm']:.4g} mm move ({alignment['candidates_tried']} "
                    f"orientation(s) tried)")
        results.append(ctx.check(f"{name}_alignment", found and not mirror, weight=weight, required=required,
                                 measured=alignment, expected="rotation and translation only, no reflection",
                                 message=text))
    return all(results)


# Cap on candidate orientations tried by align_to_reference (each costs one Boolean common).
MAX_ALIGN_CANDIDATES = 48
# Principal moments within this fraction of the largest are treated as equal (symmetric part).
MOMENT_TOL = 1e-3


def orientation_candidates(moments, ref_moments, rel=MOMENT_TOL):
    """Signed permutation matrices Q (rows of ints, det +1) to try in R = Vr Q Vc^T (pure).

    ``moments`` and ``ref_moments`` are principal moments in ascending order. Distinct
    moments give the 4 sign choices; all three equal give all 24 proper axis
    permutations. Exactly two equal (a part with an axis of rotational symmetry in its
    inertia) gives the 2 choices of that axis up or down and its index, about which the
    caller also tries turns. Returns (list of Q, spin axis index or None).
    """
    scale = max(max(moments), max(ref_moments), 1e-300)

    def equal(i, j):
        return abs(moments[i] - moments[j]) <= rel * scale or abs(ref_moments[i] - ref_moments[j]) <= rel * scale

    groups = [[0]]
    for i in (1, 2):
        if equal(groups[-1][-1], i):
            groups[-1].append(i)
        else:
            groups.append([i])
    perms = [(0, 1, 2)]
    if len(groups) == 1:
        perms = [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]
    spin = None
    if len(groups) == 2:
        spin = next(g[0] for g in groups if len(g) == 1)
    found = []
    for perm in perms:
        for signs in ((1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1), (-1, -1, -1), (-1, 1, 1), (1, -1, 1),
                      (1, 1, -1)):
            q = [[signs[r] if perm[r] == c else 0 for c in range(3)] for r in range(3)]
            if _det3(q) == 1:
                found.append(q)
    if spin is not None:  # turns about the odd axis cover the in-plane signs: keep the axis up or down
        first = min(i for i in range(3) if i != spin)
        found = [q for q in found if q[first][first] == 1]
    return found, spin


def _det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def _principal_frame(shape):
    """Centre of mass, ascending principal moments and right-handed principal axes (columns) of the solids."""
    import numpy

    centre = _centre_of_mass(shape)
    inertia = numpy.zeros((3, 3))
    for solid in shape.Solids:
        m = solid.MatrixOfInertia  # about the solid's own centre of mass, unit density
        inertia += numpy.array([[m.A11, m.A12, m.A13], [m.A21, m.A22, m.A23], [m.A31, m.A32, m.A33]])
        d = solid.CenterOfMass - centre
        d = numpy.array([d.x, d.y, d.z])
        inertia += solid.Volume * (d.dot(d) * numpy.eye(3) - numpy.outer(d, d))  # parallel axes
    moments, axes = numpy.linalg.eigh(inertia)
    if numpy.linalg.det(axes) < 0:
        axes[:, 2] = -axes[:, 2]
    return centre, [float(x) for x in moments], axes


def _rigid_matrix(rotation, centre, target):
    """App.Matrix turning by ``rotation`` (3x3) about ``centre`` and moving ``centre`` to ``target``."""
    r = rotation
    t = [target[i] - sum(r[i][j] * centre[j] for j in range(3)) for i in range(3)]
    return App.Matrix(r[0][0], r[0][1], r[0][2], t[0], r[1][0], r[1][1], r[1][2], t[1],
                      r[2][0], r[2][1], r[2][2], t[2], 0, 0, 0, 1)


def _spin_angles(moved, reference, centre, axis, limit):
    """Turns (radians) about ``axis`` through ``centre`` that put a vertex of ``moved`` on a reference
    vertex at the same height and radius. Reference vertices are taken rarest (height, radius)
    first, one per group, until ``limit`` turns are collected; the first turn is always 0."""
    import numpy

    axis = numpy.asarray(axis, float)
    side = numpy.cross(axis, [1.0, 0.0, 0.0] if abs(axis[0]) < 0.9 else [0.0, 1.0, 0.0])
    side /= numpy.linalg.norm(side)
    other = numpy.cross(axis, side)

    def polar(shape):
        out = []
        for vertex in shape.Vertexes:
            d = numpy.array([vertex.X, vertex.Y, vertex.Z]) - centre
            h, x, y = d.dot(axis), d.dot(side), d.dot(other)
            r = math.hypot(x, y)
            if r > 1e-6:
                out.append((h, r, math.atan2(y, x)))
        return out

    ref_points, points = polar(reference), polar(moved)
    if not ref_points:
        return [0.0]
    key = lambda p: (round(p[0], 3), round(p[1], 3))
    counts = {}
    for p in ref_points:
        counts[key(p)] = counts.get(key(p), 0) + 1
    anchors, seen = [], set()
    for p in sorted(ref_points, key=lambda p: (counts[key(p)], -p[1])):
        if key(p) not in seen:
            seen.add(key(p))
            anchors.append(p)
    unique = [0.0]
    for anchor in anchors:
        for p in points:
            if abs(p[0] - anchor[0]) > 1e-3 or abs(p[1] - anchor[1]) > 1e-3:
                continue
            a = math.remainder(anchor[2] - p[2], 2 * math.pi)
            if all(abs(math.remainder(a - b, 2 * math.pi)) > 1e-9 for b in unique):
                unique.append(a)
            if len(unique) >= limit:
                return unique
    return unique


def _best_rotation(shape, reference, limit, budget):
    """Best proper rigid placement of ``shape`` on ``reference`` among the candidate orientations.

    Returns (mismatch mm^3, moved shape, rotation 3x3, matrix, tried) or None. Stops early
    once the mismatch (missing plus excess) is within ``limit``.
    """
    import numpy

    centre, moments, axes = _principal_frame(shape)
    ref_centre, ref_moments, ref_axes = _principal_frame(reference)
    c = numpy.array([centre.x, centre.y, centre.z])
    rc = numpy.array([ref_centre.x, ref_centre.y, ref_centre.z])
    volume, ref_volume = sum(s.Volume for s in shape.Solids), reference.Volume
    qs, spin = orientation_candidates(moments, ref_moments)
    best, tried = None, 0

    def score(rotation):
        nonlocal best, tried
        tried += 1
        matrix = _rigid_matrix(rotation.tolist(), c, rc)
        moved, error = _kernel(shape.transformed, matrix)
        if error:
            return None
        common, error = _kernel(lambda: moved.common(reference).Volume)
        if error:
            return None
        mismatch = max(volume + ref_volume - 2 * common, 0.0)
        if best is None or mismatch < best[0]:
            best = (mismatch, moved, rotation, matrix)
        return moved

    share = max(budget // len(qs), 1)
    for q in qs:
        if tried >= budget or (best and best[0] <= limit):
            break
        base = ref_axes @ numpy.array(q, float) @ axes.T
        moved = score(base)
        if spin is None or moved is None or best[0] <= limit:
            continue
        u = ref_axes[:, spin]
        for angle in _spin_angles(moved, reference, rc, u, share)[1:]:
            if tried >= budget or best[0] <= limit:
                break
            k = numpy.array([[0, -u[2], u[1]], [u[2], 0, -u[0]], [-u[1], u[0], 0]])
            turn = numpy.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * (k @ k)
            score(turn @ base)
    return best + (tried,) if best else None


def align_to_reference(shape, reference, limit=0.02, *, max_candidates=MAX_ALIGN_CANDIDATES):
    """Bring ``shape`` onto ``reference`` by a rotation and a translation (never a reflection).

    Centre of mass goes onto centre of mass and principal axes onto principal axes;
    each sign and, for equal moments, axis order or turn about the symmetry axis is
    tried (at most ``max_candidates``), keeping the orientation with the least
    missing plus excess volume and stopping early once it is within ``limit`` mm^3.
    When the best rotation is outside ``limit``, the mirror image is tried the same way
    for diagnosis only. Returns (moved shape or None, report). Never raises on bad geometry.
    """
    found, error = _kernel(_best_rotation, shape, reference, limit, max_candidates)
    if found is None:
        return None, {"matrix": None, "error": error or "no orientation could be compared"}
    mismatch, moved, rotation, matrix, tried = found
    turn = App.Rotation(App.Matrix(*[float(x) for row in rotation for x in list(row) + [0]], 0, 0, 0, 1))
    move = App.Vector(matrix.A14, matrix.A24, matrix.A34)
    shift = _centre_of_mass(moved) - _centre_of_mass(shape)
    info = {"mismatch_mm3": mismatch, "candidates_tried": tried,
            "rotation_deg": math.degrees(turn.Angle), "rotation_axis": turn.Axis,
            "translation_mm": move, "translation_length_mm": shift.Length,
            "matrix": [[matrix.A11, matrix.A12, matrix.A13, matrix.A14], [matrix.A21, matrix.A22, matrix.A23, matrix.A24],
                       [matrix.A31, matrix.A32, matrix.A33, matrix.A34]],
            "mirror_only": False, "mirror_mismatch_mm3": None}
    if mismatch > limit:
        mirrored, error = _kernel(shape.mirror, _centre_of_mass(shape), App.Vector(0, 0, 1))
        mirror, error = _kernel(_best_rotation, mirrored, reference, limit, max_candidates) if mirrored else (None, error)
        if mirror is not None:
            info["mirror_mismatch_mm3"] = mirror[0]
            info["mirror_only"] = mirror[0] <= limit
            info["candidates_tried"] += mirror[4]
    return moved, info


def apply_alignment(shape, info):
    """``shape`` moved by the transform an ``align_to_reference`` report records (None if none).

    Works on the rounded copy in a check's ``measured`` too: the rotation is re-orthonormalised.
    """
    if not info or not info.get("matrix"):
        return None
    import numpy

    m = numpy.array(info["matrix"], float)
    u, _, vt = numpy.linalg.svd(m[:, :3])
    r = u @ vt  # nearest rotation to the rounded one
    return _kernel(shape.transformed, App.Matrix(*r[0], m[0][3], *r[1], m[1][3], *r[2], m[2][3], 0, 0, 0, 1))[0]


def _align(shape, reference, rotations):
    """Move shape centre of mass onto the reference's, trying each rotation; return (moved, info)."""
    centre, error = _kernel(_centre_of_mass, shape)
    target = reference.CenterOfMass if hasattr(reference, "CenterOfMass") else _centre_of_mass(reference)
    if error:
        return None, None
    best = None
    for rotation in rotations or [App.Rotation()]:
        placement = App.Placement(target - centre, rotation, centre)
        moved, error = _kernel(shape.transformed, placement.toMatrix())
        if error:
            continue
        diff = volume_difference(moved, reference, math.inf)
        if diff["error"] is None:
            total = diff["missing_mm3"] + diff["excess_mm3"]
            if best is None or total < best[0]:
                best = (total, moved, {"offset": (target - centre).Length,
                                       "rotation_deg": math.degrees(rotation.Angle)})
    return (best[1], best[2]) if best else (None, None)


def bounding_box(shape, digits=4):
    box = shape.BoundBox
    return {"min": [round(box.XMin, digits), round(box.YMin, digits), round(box.ZMin, digits)],
            "max": [round(box.XMax, digits), round(box.YMax, digits), round(box.ZMax, digits)]}


def overall_size(shape):
    """Bounding-box lengths (x, y, z), or None for a null shape."""
    if shape is None or shape.isNull():
        return None
    box = shape.BoundBox
    return [box.XLength, box.YLength, box.ZLength]


def bounding_box_check(ctx, shape, *, size=None, min=None, max=None, tol=0.01, name="bounding_box",
                       required=False, weight=1.0):
    """Check overall size and/or the min and max corners of the bounding box within ``tol`` mm."""
    expected, measured = {}, {}
    null = shape is None or shape.isNull()
    if size is not None:
        expected["size"], measured["size"] = list(size), None if null else overall_size(shape)
    if min is not None or max is not None:
        box = None if null else bounding_box(shape, 6)
        if min is not None:
            expected["min"], measured["min"] = list(min), box and box["min"]
        if max is not None:
            expected["max"], measured["max"] = list(max), box and box["max"]
    return ctx.measure(name, measured, expected, tol, required=required, weight=weight)


# --------------------------------------------------------------------------- features without a reference

AXES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}


def _unit(v):
    n = math.sqrt(sum(c * c for c in v))
    if n == 0:
        raise ValueError("zero-length axis")
    v = [c / n for c in v]
    # One sign per line: the largest component positive.
    k = max(range(3), key=lambda i: abs(v[i]))
    return tuple(-c if v[k] < 0 else c for c in v)


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(v):
    return math.sqrt(_dot(v, v))


def _line_distance(point, origin, axis):
    """Distance from a point to the line through origin along a unit axis."""
    return _norm(_cross(_sub(point, origin), axis))


def group_cylinders(faces, tol=1e-4):
    """Merge cylinder pieces that share axis and radius into features (pure).

    ``faces`` items: {"radius", "axis" (3), "origin" (3, a point on the axis),
    "extent" ([t0, t1] along the unit axis from origin), "hole" (bool)}.
    Returns [{"diameter", "centre", "axis", "length", "hole"}] sorted by centre.
    """
    groups = []
    for face in faces:
        axis = _unit(face["axis"])
        origin = tuple(face["origin"])
        flipped = _dot(axis, face["axis"]) < 0
        t0, t1 = sorted(-t if flipped else t for t in face["extent"])
        for g in groups:
            if (abs(g["radius"] - face["radius"]) <= tol and g["hole"] == face["hole"]
                    and _norm(_cross(g["axis"], axis)) <= tol and _line_distance(origin, g["origin"], g["axis"]) <= tol):
                shift = _dot(_sub(origin, g["origin"]), g["axis"])
                g["t"] = [min(g["t"][0], t0 + shift), max(g["t"][1], t1 + shift)]
                break
        else:
            groups.append({"radius": face["radius"], "axis": axis, "origin": origin, "t": [t0, t1], "hole": face["hole"]})
    found = []
    for g in groups:
        mid = (g["t"][0] + g["t"][1]) / 2
        centre = tuple(o + a * mid for o, a in zip(g["origin"], g["axis"]))
        found.append({"diameter": 2 * g["radius"], "centre": [round(c, 9) for c in centre], "axis": list(g["axis"]),
                      "length": g["t"][1] - g["t"][0], "hole": g["hole"]})
    return sorted(found, key=lambda h: tuple(round(c, 6) for c in h["centre"]))


def cylinders(shape, tol=1e-4):
    """Cylindrical features of a shape: holes (material outside) and bosses/pins, merged per axis."""
    faces = []
    if shape is None or shape.isNull():
        return []
    for face in shape.Faces:
        surface = face.Surface
        if type(surface).__name__ != "Cylinder":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2, (v0 + v1) / 2
        point, normal = face.valueAt(u, v), face.normalAt(u, v)
        axis = _unit((surface.Axis.x, surface.Axis.y, surface.Axis.z))
        origin = (surface.Center.x, surface.Center.y, surface.Center.z)
        radial = _sub((point.x, point.y, point.z), origin)
        radial = _sub(radial, tuple(a * _dot(radial, axis) for a in axis))
        box = face.BoundBox
        corners = [(x, y, z) for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax) for z in (box.ZMin, box.ZMax)]
        ts = [_dot(_sub(c, origin), axis) for c in corners]
        faces.append({"radius": surface.Radius, "axis": axis, "origin": origin, "extent": [min(ts), max(ts)],
                      "hole": _dot((normal.x, normal.y, normal.z), radial) < 0})
    return group_cylinders(faces, tol)


def find_holes(shape, tol=1e-4):
    """Holes of a shape (cylindrical faces with material outside), one entry per axis."""
    return [h for h in cylinders(shape, tol) if h["hole"]]


def _expected_axis(axis):
    return _unit(AXES[axis.upper()] if isinstance(axis, str) else axis)


def match_holes(found, expected, tol):
    """Pair each expected hole with the nearest unused found hole on a parallel axis (pure).

    ``expected`` items: {"diameter", "centre" (2 or 3 numbers), "axis" ("X", "Y",
    "Z" or a vector, default "Z"), optional "name"}. A 2-number centre is in the
    plane across the axis (x, y for Z; y, z for X; x, z for Y). Returns a list of
    (expected, found or None, axis offset).
    """
    used, pairs = set(), []
    for item in expected:
        axis = _expected_axis(item.get("axis", "Z"))
        centre = list(item["centre"])
        if len(centre) == 2:
            free = [i for i in range(3) if abs(axis[i]) < 0.5]
            point = [0.0, 0.0, 0.0]
            for index, value in zip(free, centre):
                point[index] = value
            centre = point
        best = None
        for index, hole in enumerate(found):
            if index in used or _norm(_cross(axis, hole["axis"])) > 1e-6:
                continue
            offset = _line_distance(centre, hole["centre"], hole["axis"])
            if best is None or offset < best[1]:
                best = (index, offset)
        if best is not None and best[1] <= max(tol * 10, item["diameter"] / 2):
            used.add(best[0])
            pairs.append((item, found[best[0]], best[1]))
        else:
            pairs.append((item, None, None))
    return pairs


def hole_checks(ctx, shape, expected, *, tol=0.01, count=True, name="holes", required=False, weight=1.0):
    """Check hole count and each expected hole's diameter and axis position within ``tol`` mm.

    Records ``<name>_count`` (when ``count``) and ``<name>_<label>`` per expected
    hole (label from "name", else its index). Works on the result shape, so pockets,
    hole features or cuts all count. Bosses and pins are not holes.
    """
    found = find_holes(shape, tol / 10)
    ok = True
    if count:
        ok &= ctx.check(f"{name}_count", len(found) == len(expected), weight=weight, required=required,
                        measured=len(found), expected=len(expected),
                        message=f"{len(found)} hole(s), expected {len(expected)}")
    for index, (item, hole, offset) in enumerate(match_holes(found, expected, tol)):
        label = item.get("name", str(index + 1))
        if hole is None:
            ok &= ctx.check(f"{name}_{label}", False, weight=weight, required=required, measured=None,
                            expected=item, message="no hole on a parallel axis near the expected position")
            continue
        d_ok = abs(hole["diameter"] - item["diameter"]) <= tol
        p_ok = offset <= tol
        ok &= ctx.check(f"{name}_{label}", d_ok and p_ok, weight=weight, required=required,
                        measured={"diameter": hole["diameter"], "centre": hole["centre"], "axis_offset": offset},
                        expected={**item, "tol": tol},
                        message=f"diameter {hole['diameter']:.4f} (expected {item['diameter']}), "
                                f"axis {offset:.4f} mm from expected position, tol {tol}")
    return bool(ok)


def planar_offsets(shape, normal):
    """Offsets along ``normal`` of the shape's planar faces whose normal is parallel to it."""
    if shape is None or shape.isNull():
        return []
    axis = _expected_axis(normal)
    offsets = set()
    for face in shape.Faces:
        if type(face.Surface).__name__ != "Plane":
            continue
        n = face.Surface.Axis
        if _norm(_cross((n.x, n.y, n.z), axis)) > 1e-6:
            continue
        p = face.Vertexes[0].Point if face.Vertexes else face.Surface.Position
        offsets.add(round(_dot((p.x, p.y, p.z), axis), 9))
    return sorted(offsets)


def face_at_offset(ctx, shape, normal, offset, *, tol=0.01, name=None, required=False, weight=1.0):
    """Check that a planar face across ``normal`` ("X", "Y", "Z" or a vector) lies at ``offset`` mm."""
    offsets = planar_offsets(shape, normal)
    nearest = min(offsets, key=lambda o: abs(o - offset)) if offsets else None
    label = normal if isinstance(normal, str) else "n"
    return ctx.check(name or f"face_{label}_{offset:g}", nearest is not None and abs(nearest - offset) <= tol,
                     weight=weight, required=required, measured=nearest, expected={"offset": offset, "tol": tol},
                     message=f"nearest planar face at {nearest}, expected {offset} ± {tol}")


def distance(a, b):
    """Distance between two features: points (sequences or vectors), holes (axis to axis when
    parallel, else centre to centre) or shapes (minimum distance). None when not measurable."""
    def point(p):
        return (p.x, p.y, p.z) if hasattr(p, "x") else tuple(p) + (0.0,) * (3 - len(p))

    if isinstance(a, dict) and isinstance(b, dict):
        if _norm(_cross(a["axis"], b["axis"])) <= 1e-6:
            return _line_distance(b["centre"], a["centre"], a["axis"])
        return _norm(_sub(a["centre"], b["centre"]))
    if hasattr(a, "distToShape") and hasattr(b, "distToShape"):
        value, _ = _kernel(lambda: a.distToShape(b)[0])
        return value
    if a is None or b is None:
        return None
    return _norm(_sub(point(a), point(b)))


# --------------------------------------------------------------------------- preservation for edit tasks


def _region_solid(region):
    import Part

    items = region if isinstance(region, (list, tuple)) else [region]
    solids = []
    for item in items:
        if hasattr(item, "XMin"):
            solids.append(Part.makeBox(max(item.XLength, 1e-6), max(item.YLength, 1e-6), max(item.ZLength, 1e-6),
                                       App.Vector(item.XMin, item.YMin, item.ZMin)))
        else:
            solids.append(item)
    shape = solids[0]
    for extra in solids[1:]:
        shape = shape.fuse(extra)
    return shape


def region_unchanged(ctx, start, shape, region, *, tol=0.01, name="outside_region_unchanged", required=True,
                     weight=1.0):
    """Check that the candidate equals the start shape everywhere outside ``region``.

    ``region`` is an App.BoundBox, a solid, or a list of them: the declared zone
    the edit may touch. Material removed from or added to the start shape outside
    it, beyond ``tol`` mm^3 each way, fails.
    """
    import Part

    report = shape_report(shape)
    if report["null"] or not report["solids"]:
        return ctx.check(name, False, weight=weight, required=required, measured=None, expected={"max_mm3": tol},
                         message="candidate has no solid to compare")
    box = App.BoundBox(start.BoundBox)
    box.add(shape.BoundBox)
    box.enlarge(1.0)
    envelope = Part.makeBox(box.XLength, box.YLength, box.ZLength, App.Vector(box.XMin, box.YMin, box.ZMin))
    outside = envelope.cut(_region_solid(region))
    before = start.common(outside)
    after, error = _kernel(shape.common, outside)
    diff = volume_difference(after, before, tol) if after is not None else {"missing_mm3": None, "excess_mm3": None,
                                                                            "error": error}
    if after is not None and not after.Solids and not before.Solids:
        diff = {"pass": True, "missing_mm3": 0.0, "excess_mm3": 0.0, "error": None}
    ok = diff.get("error") is None and diff["missing_mm3"] is not None and \
        diff["missing_mm3"] <= tol and diff["excess_mm3"] <= tol
    return ctx.check(name, ok, weight=weight, required=required,
                     measured={"removed_mm3": diff["missing_mm3"], "added_mm3": diff["excess_mm3"]},
                     expected={"max_mm3": tol},
                     message=(f"outside the edit region: {diff['missing_mm3']} mm^3 removed, "
                              f"{diff['excess_mm3']} mm^3 added") + (f" ({diff['error']})" if diff.get("error") else ""))


def _depends_on(obj, names):
    return any(o.Name in names for o in getattr(obj, "OutListRecursive", []))


def _fingerprint(shape):
    if shape is None or shape.isNull():
        return None
    box = shape.BoundBox
    values, _ = _kernel(lambda: [shape.Volume, shape.Area, shape.Length,
                                 box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax])
    return values


def objects_unchanged(ctx, start_doc, doc, *, changed=(), compare_shapes=True, tol=1e-6,
                      name="untouched_objects_kept", required=False, weight=1.0):
    """Check that every start-model object outside ``changed`` keeps its name, type and placement.

    With ``compare_shapes``, objects that do not depend on a changed object must
    also keep their shape (volume, area, length and bounding box within ``tol``).
    Origins and their axes and planes are skipped. New objects are allowed.
    """
    changed = set(changed)
    problems = {}
    for old in start_doc.Objects:
        if old.Name in changed or old.TypeId.startswith(("App::Origin", "App::Line", "App::Plane")):
            continue
        new = doc.getObject(old.Name)
        if new is None:
            problems[old.Name] = "missing"
            continue
        if new.TypeId != old.TypeId:
            problems[old.Name] = f"type {new.TypeId}, was {old.TypeId}"
            continue
        if hasattr(old, "Placement") and hasattr(new, "Placement"):
            a, b = old.Placement, new.Placement
            if (a.Base - b.Base).Length > tol or abs((a.Rotation.inverted() * b.Rotation).Angle) > max(tol, 1e-9):
                problems[old.Name] = "placement changed"
                continue
        if compare_shapes and hasattr(old, "Shape") and not _depends_on(old, changed):
            before, after = _fingerprint(old.Shape), _fingerprint(getattr(new, "Shape", None))
            if not within(after, before, tol, 1e-9):
                problems[old.Name] = "shape changed"
    return ctx.check(name, not problems, weight=weight, required=required, measured=problems or None,
                     expected="unchanged", message=f"{len(problems)} untouched object(s) changed: "
                     + ", ".join(f"{k} {v}" for k, v in sorted(problems.items())) if problems
                     else "all untouched objects kept")


def named_values(doc):
    """Named sketch dimensions and spreadsheet aliases with their current values (mm or plain).

    Names used more than once map to None.
    """
    values = {}

    def put(name, value):
        values[name] = None if name in values else value

    for obj in doc.Objects:
        if obj.TypeId == "Sketcher::SketchObject":
            for index, constraint in enumerate(obj.Constraints):
                if constraint.Name:
                    try:
                        put(constraint.Name, obj.getDatum(index).Value)
                    except Exception:
                        continue  # a named constraint that is not a dimension has no value
        elif obj.TypeId == "Spreadsheet::Sheet":
            for cell in _sheet_cells(obj):
                alias = obj.getAlias(cell)
                if alias:
                    value = obj.get(cell)
                    put(alias, getattr(value, "Value", value))
    return values


def _sheet_cells(sheet):
    return sheet.getUsedCells() if hasattr(sheet, "getUsedCells") else []


# --------------------------------------------------------------------------- parametric behaviour


class Parameter:
    """A named driving value in a document: a sketch dimension, a spreadsheet cell or a property.

    ``set`` changes it the way a designer would: a sketch dimension or property
    driven by a plain spreadsheet reference changes that cell; one driven by any
    other expression has the expression lifted while the value is set.
    """

    def __init__(self, doc, kind, obj, key, label):
        self.doc, self.kind, self.obj, self.key, self.label = doc, kind, obj, key, label

    def __repr__(self):
        return f"Parameter({self.label})"

    def _path(self):
        if self.kind == "constraint":
            name = self.obj.Constraints[self.key].Name
            return [f".Constraints.{name}", f"Constraints.{name}", f".Constraints[{self.key}]", f"Constraints[{self.key}]"]
        return [self.key, f".{self.key}"]

    def expression(self):
        engine = dict(getattr(self.obj, "ExpressionEngine", []) or [])
        for path in self._path():
            if path in engine:
                return path, engine[path]
        return None, None

    def get(self):
        if self.kind == "constraint":
            return self.obj.getDatum(self.key).Value
        if self.kind == "cell":
            value = self.obj.get(self.key)
            return float(getattr(value, "Value", value))
        value = getattr(self.obj, self.key)
        return float(getattr(value, "Value", value))

    def driver(self):
        """The spreadsheet cell behind a plain ``Sheet.alias`` expression, else None."""
        _, expression = self.expression()
        match = re.fullmatch(r"\s*(?:<<(.+?)>>|([A-Za-z_]\w*))\.([A-Za-z_]\w*)\s*", expression or "")
        if not match:
            return None
        sheet_name = match.group(1) or match.group(2)
        sheets = [o for o in self.doc.Objects if o.TypeId == "Spreadsheet::Sheet"
                  and sheet_name in (o.Name, o.Label)]
        if len(sheets) != 1:
            return None
        sheet, ref = sheets[0], match.group(3)
        cell = sheet.getCellFromAlias(ref) or (ref if re.fullmatch(r"[A-Z]{1,2}\d+", ref) else None)
        return Parameter(self.doc, "cell", sheet, cell, f"{sheet.Name}.{cell}") if cell else None

    def _write(self, value):
        if self.kind == "constraint":
            self.obj.setDatum(self.key, App.Units.Quantity(f"{value} mm"))
        elif self.kind == "cell":
            self.obj.set(self.key, str(value))
        else:
            current = getattr(self.obj, self.key)
            setattr(self.obj, self.key, type(current)(value) if isinstance(current, (int, float)) else value)

    @contextmanager
    def set(self, value):
        """Drive to ``value`` (mm for lengths), recompute, yield; then restore and recompute."""
        driver = self.driver()
        if driver is not None:
            with driver.set(value):
                yield
            return
        path, expression = self.expression()
        saved = (self.obj.getContents(self.key) if self.kind == "cell" else
                 self.obj.getDatum(self.key) if self.kind == "constraint" else getattr(self.obj, self.key))
        try:
            try:
                if expression is not None:
                    self.obj.setExpression(path, None)
                self._write(value)
            except Exception as error:
                # A reference (non-driving) dimension or a conflicting sketch cannot be driven.
                raise CandidateError(f"Parameter {self.label} cannot be set to {value}: {error}") from error
            _kernel(self.doc.recompute)
            yield
        finally:
            if self.kind == "cell":
                self.obj.set(self.key, saved)
            elif self.kind == "constraint":
                self.obj.setDatum(self.key, saved)
            else:
                setattr(self.obj, self.key, saved)
            if expression is not None:
                self.obj.setExpression(path, expression)
            _kernel(self.doc.recompute)


def find_parameter(doc, name):
    """Resolve a parameter by name: a named sketch dimension, else a spreadsheet alias, else
    ``Object.Property``. Returns (Parameter or None, problem text or None)."""
    found = []
    for obj in doc.Objects:
        if obj.TypeId == "Sketcher::SketchObject":
            found += [Parameter(doc, "constraint", obj, i, f"{obj.Name}.{name}")
                      for i, c in enumerate(obj.Constraints) if c.Name == name]
    if not found:
        for obj in doc.Objects:
            if obj.TypeId == "Spreadsheet::Sheet":
                cell = obj.getCellFromAlias(name)
                if cell:
                    found.append(Parameter(doc, "cell", obj, cell, f"{obj.Name}.{name}"))
    if not found and "." in name:
        obj_name, prop = name.split(".", 1)
        obj = doc.getObject(obj_name)
        if obj is not None and prop in obj.PropertiesList:
            found.append(Parameter(doc, "property", obj, prop, name))
    if len(found) > 1:
        return None, f"{name} is defined {len(found)} times"
    return (found[0], None) if found else (None, f"no dimension, alias or property named {name}")


def length_parameters(doc):
    """Names of every editable length a designer could drive: named sketch dimensions,
    spreadsheet aliases and the Length/Length2 of Part Design additive and subtractive features."""
    names = [n for n, v in named_values(doc).items() if v is not None]
    for obj in doc.Objects:
        if obj.TypeId.startswith("PartDesign::") and obj.TypeId.endswith(("Pad", "Pocket")):
            names += [f"{obj.Name}.{p}" for p in ("Length", "Length2") if p in obj.PropertiesList]
    return names


@contextmanager
def edited(doc, name, value):
    """Context manager: drive the named parameter to ``value`` and recompute, restoring afterwards."""
    parameter, problem = find_parameter(doc, name)
    if parameter is None:
        raise KeyError(problem)
    with parameter.set(value):
        yield parameter


def parametric_check(ctx, name, doc, parameter, value, check, *, required=False, weight=1.0):
    """Change a named parameter, recompute, re-check, restore.

    ``parameter`` is a name (see ``find_parameter``) or a list of names, any one
    of which may drive the change (for a dimension the task does not name).
    ``value`` is the new value, or a function of the current one. ``check(doc)``
    returns a bool or (bool, detail). Records one check named ``name``.
    """
    names = [parameter] if isinstance(parameter, str) else list(parameter)
    tried = {}
    for item in names:
        found, problem = find_parameter(doc, item)
        if found is None:
            tried[item] = problem
            continue
        target = value(found.get()) if callable(value) else value
        with found.set(target):
            if invalid_objects(doc):
                outcome = (False, {"invalid_objects": invalid_objects(doc)})
            else:
                outcome = check(doc)
        passed, detail = outcome if isinstance(outcome, tuple) else (outcome, None)
        if passed:
            return ctx.check(name, True, weight=weight, required=required, measured={"parameter": found.label,
                             "value": target}, expected="result follows the edit", detail=detail,
                             message=f"{found.label} = {target}: result matches")
        tried[found.label] = _plain(detail) if detail is not None else "result does not match"
    return ctx.check(name, False, weight=weight, required=required, measured=tried, expected="result follows the edit",
                     message=f"no parameter among {names[:6]}{'...' if len(names) > 6 else ''} drives the change")


def geometry_matches(reference, tol=0.01):
    """A ``parametric_check`` check: the document's result shape equals ``reference`` (Boolean differences)."""
    def check(doc):
        shape = result_shape(doc)
        report = shape_report(shape)
        if not report["valid"] or report["solids"] != 1:
            return False, {"problems": report["problems"], "solids": report["solids"]}
        diff = volume_difference(shape, reference, tol)
        return diff["pass"], diff
    return check


# --------------------------------------------------------------------------- 2D drawings (DXF)

DXF_UNITS = {0: "unitless", 1: "in", 2: "ft", 3: "mi", 4: "mm", 5: "cm", 6: "m", 7: "km", 8: "uin", 9: "mil",
             10: "yd", 11: "angstrom", 12: "nm", 13: "um", 14: "dm"}
DXF_GEOMETRY = {"LINE", "CIRCLE", "ARC", "LWPOLYLINE", "POLYLINE"}
# Entity types that become edges in FreeCAD's importer (kept for older verifiers).
DXF_EDGE_ENTITIES = {"LINE", "LWPOLYLINE", "POLYLINE", "VERTEX", "SEQEND", "CIRCLE", "ARC", "ELLIPSE", "SPLINE"}


def parse_dxf(text):
    """Parse ASCII DXF text into {"units", "entities"} (pure). Raises ValueError when malformed.

    Each entity is {"type", "layer", "codes": [(code, value), ...]}; POLYLINE
    entities carry their VERTEX records in "vertices". Only the HEADER and
    ENTITIES sections are read; block definitions are not expanded.
    """
    lines = text.splitlines()
    if len(lines) < 2:
        raise ValueError("empty DXF")
    pairs = []
    for i in range(0, len(lines) - 1, 2):
        raw = lines[i].strip()
        try:
            pairs.append((int(raw), lines[i + 1].strip()))
        except ValueError:
            raise ValueError(f"bad group code {raw[:20]!r} at line {i + 1}") from None
    if not any(code == 0 and value == "SECTION" for code, value in pairs):
        raise ValueError("no SECTION in DXF")
    units, section, variable, entities, current, polyline = None, None, None, [], None, None
    for index, (code, value) in enumerate(pairs):
        if code == 0:
            if current is not None:
                if current["type"] == "VERTEX" and polyline is not None:
                    polyline["vertices"].append(current)
                elif current["type"] == "SEQEND":
                    polyline = None
                else:
                    entities.append(current)
                    polyline = current if current["type"] == "POLYLINE" else polyline
                current = None
            if value == "SECTION":
                section = pairs[index + 1][1] if index + 1 < len(pairs) and pairs[index + 1][0] == 2 else None
            elif value in ("ENDSEC", "EOF"):
                section = None
            elif section == "ENTITIES":
                current = {"type": value, "layer": "0", "codes": [], "vertices": []}
        elif section == "HEADER":
            if code == 9:
                variable = value
            elif variable == "$INSUNITS" and code == 70:
                units = int(value)
        elif current is not None:
            if code == 8:
                current["layer"] = value
            current["codes"].append((code, value))
    if current is not None:
        entities.append(current)
    return {"units": units, "entities": entities}


def read_dxf(path):
    """Read a DXF candidate into a drawing (see ``parse_dxf``), or raise CandidateError."""
    path = candidate_file(path)
    data = path.read_bytes()
    if data.startswith(b"AutoCAD Binary DXF"):
        raise CandidateError(f"Binary DXF is not supported: {path.name}")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    try:
        return drawing_from_text(text)
    except (ValueError, IndexError, ZeroDivisionError, OverflowError) as error:
        raise CandidateError(f"Malformed DXF {path.name}: {error}") from error


def drawing_from_text(text):
    """A drawing from ASCII DXF text (pure): ``parse_dxf`` plus decomposed geometry."""
    drawing = parse_dxf(text)
    drawing["primitives"], drawing["flat"], drawing["degenerate"] = _primitives(drawing["entities"])
    return drawing


def _num(codes, code, default=0.0):
    for c, v in codes:
        if c == code:
            return float(v)
    return default


def _bulge_arc(p1, p2, bulge):
    """Arc for a polyline segment with a bulge: ("arc", centre, radius, start_deg, end_deg)."""
    s = (1 / bulge - bulge) / 2
    cx = (p1[0] + p2[0]) / 2 - s * (p2[1] - p1[1]) / 2
    cy = (p1[1] + p2[1]) / 2 + s * (p2[0] - p1[0]) / 2
    r = math.hypot(p1[0] - cx, p1[1] - cy)
    a1 = math.degrees(math.atan2(p1[1] - cy, p1[0] - cx))
    a2 = math.degrees(math.atan2(p2[1] - cy, p2[0] - cx))
    return ("arc", (cx, cy), r) + ((a1, a2) if bulge > 0 else (a2, a1))


def _arc(centre, r, start, end):
    # Round first: a centre off by 1e-16 turns 0 degrees into 359.999... and wraps the arc.
    start = round(start, 9) % 360.0
    end = round(end, 9) % 360.0
    if end <= start + 1e-12:
        end += 360.0
    return ("arc", centre, r, start, end)


def _polyline_segments(points, closed):
    """points: [(x, y, bulge)]. Returns primitives for each segment."""
    out = []
    count = len(points) if closed else len(points) - 1
    for i in range(max(count, 0)):
        x1, y1, b = points[i]
        x2, y2, _ = points[(i + 1) % len(points)]
        if abs(b) > 1e-12 and (x1, y1) != (x2, y2):
            _, centre, radius, start, end = _bulge_arc((x1, y1), (x2, y2), b)
            out.append(_arc(centre, radius, start, end))
        else:
            out.append(("line", (x1, y1), (x2, y2)))
    return out


def _vertices(codes):
    """LWPOLYLINE vertex list from its group codes: [(x, y, bulge)]."""
    points = []
    for code, value in codes:
        if code == 10:
            points.append([float(value), 0.0, 0.0])
        elif code == 20 and points:
            points[-1][1] = float(value)
        elif code == 42 and points:
            points[-1][2] = float(value)
    return [tuple(p) for p in points]


def _primitives(entities):
    """Decompose geometry entities into ("line", p1, p2) and ("arc", c, r, a0, a1) tuples tagged
    with their layer: [(primitive, layer)]. Returns (primitives, flat, degenerate count)."""
    out, flat, degenerate = [], True, 0
    for entity in entities:
        kind, codes, layer = entity["type"], entity["codes"], entity["layer"]
        nz = _num(codes, 230, 1.0)
        mirror = nz < 0
        if abs(_num(codes, 210)) > 1e-9 or abs(_num(codes, 220)) > 1e-9:
            flat = False
        sx = -1.0 if mirror else 1.0
        items = []
        if kind == "LINE":
            if abs(_num(codes, 30)) > 1e-9 or abs(_num(codes, 31)) > 1e-9:
                flat = False
            items.append(("line", (_num(codes, 10), _num(codes, 20)), (_num(codes, 11), _num(codes, 21))))
        elif kind in ("CIRCLE", "ARC"):
            if abs(_num(codes, 30)) > 1e-9:
                flat = False
            centre, r = (sx * _num(codes, 10), _num(codes, 20)), _num(codes, 40)
            if r <= 0:
                degenerate += 1
                continue
            if kind == "CIRCLE":
                items.append(("arc", centre, r, 0.0, 360.0))
            else:
                start, end = _num(codes, 50), _num(codes, 51)
                if mirror:
                    start, end = 180.0 - end, 180.0 - start
                items.append(_arc(centre, r, start, end))
        elif kind == "LWPOLYLINE":
            if abs(_num(codes, 38)) > 1e-9:
                flat = False
            points = [(sx * x, y, -b if mirror else b) for x, y, b in _vertices(codes)]
            items += _polyline_segments(points, int(_num(codes, 70, 0)) & 1)
        elif kind == "POLYLINE":
            flags = int(_num(codes, 70, 0))
            if flags & (16 | 64):
                continue  # meshes and polyface meshes are not 2D geometry; reported as other types
            points = []
            for vertex in entity["vertices"]:
                vc = vertex["codes"]
                if abs(_num(vc, 30)) > 1e-9:
                    flat = False
                points.append((sx * _num(vc, 10), _num(vc, 20), (-1 if mirror else 1) * _num(vc, 42)))
            items += _polyline_segments(points, flags & 1)
        out += [(item, layer) for item in items]
    return out, flat, degenerate


def _merge_intervals(intervals, gap):
    merged = []
    for a, b in sorted(intervals):
        if merged and a <= merged[-1][1] + gap:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def canonical(primitives, tol=1e-6):
    """Merge primitives into maximal lines, arcs and full circles (pure).

    Independent of entity order, direction and of how outlines are split into
    segments or polylines. Zero-length pieces are dropped. Returns
    {"lines": [((x1, y1), (x2, y2))], "circles": [(cx, cy, r)], "arcs": [(cx, cy, r, a0, a1)]}.
    """
    line_groups, arc_groups = [], []
    for item in primitives:
        if item[0] == "line":
            (x1, y1), (x2, y2) = item[1], item[2]
            length = math.hypot(x2 - x1, y2 - y1)
            if length <= tol:
                continue
            ux, uy = (x2 - x1) / length, (y2 - y1) / length
            if ux < -1e-12 or (abs(ux) <= 1e-12 and uy < 0):
                ux, uy = -ux, -uy
            offset = -uy * x1 + ux * y1
            t1, t2 = sorted((ux * x1 + uy * y1, ux * x2 + uy * y2))
            for g in line_groups:
                # Orient against the group, not by the sign of ux: pieces of one
                # near-vertical line can differ in that sign.
                flip = -1.0 if g["u"][0] * ux + g["u"][1] * uy < 0 else 1.0
                gx, gy = flip * ux, flip * uy
                g_offset = -gy * x1 + gx * y1
                s1, s2 = sorted((gx * x1 + gy * y1, gx * x2 + gy * y2))
                if abs(g["u"][0] * gy - g["u"][1] * gx) * max(abs(s1), abs(s2), 1) <= tol and abs(g["offset"] - g_offset) <= tol:
                    g["spans"].append((s1, s2))
                    break
            else:
                line_groups.append({"u": (ux, uy), "offset": offset, "spans": [(t1, t2)]})
        else:
            _, (cx, cy), r, a0, a1 = item
            for g in arc_groups:
                if math.hypot(g["c"][0] - cx, g["c"][1] - cy) <= tol and abs(g["r"] - r) <= tol:
                    g["spans"].append((a0, a1))
                    break
            else:
                arc_groups.append({"c": (cx, cy), "r": r, "spans": [(a0, a1)]})
    lines = []
    for g in line_groups:
        (ux, uy), off = g["u"], g["offset"]
        for t1, t2 in _merge_intervals(g["spans"], tol):
            ends = sorted([(round(-uy * off + ux * t, 9), round(ux * off + uy * t, 9)) for t in (t1, t2)])
            lines.append(tuple(ends))
    circles, arcs = [], []
    for g in arc_groups:
        gap = math.degrees(tol / g["r"])
        pieces = []
        for a0, a1 in g["spans"]:
            pieces += [(a0, min(a1, 360.0))] + ([(0.0, a1 - 360.0)] if a1 > 360.0 else [])
        merged = _merge_intervals(pieces, gap)
        covered = sum(b - a for a, b in merged)
        cx, cy, r = round(g["c"][0], 9), round(g["c"][1], 9), round(g["r"], 9)
        if covered >= 360.0 - gap or (len(merged) == 1 and merged[0][0] <= gap and merged[0][1] >= 360 - gap):
            circles.append((cx, cy, r))
            continue
        if len(merged) > 1 and merged[0][0] <= gap and merged[-1][1] >= 360.0 - gap:
            first = merged.pop(0)
            merged[-1][1] = first[1] + 360.0
        arcs += [(cx, cy, r, round(a, 9), round(b, 9)) for a, b in merged]
    return {"lines": sorted(lines), "circles": sorted(circles), "arcs": sorted(arcs)}


def _arc_points(arc):
    cx, cy, r, a0, a1 = arc
    return [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in (a0, a1)]


def _flatten(item):
    if isinstance(item, (int, float)):
        return [float(item)]
    return [x for part in item for x in _flatten(part)]


def _is_segment(item):
    return (isinstance(item, (list, tuple)) and len(item) == 2
            and all(isinstance(p, (list, tuple)) and len(p) == 2 for p in item))


def _same_item(a, b, tol):
    fa, fb = _flatten(a), _flatten(b)
    if len(fa) != len(fb):
        return False
    if all(abs(x - y) <= tol for x, y in zip(fa, fb)):
        return True
    if _is_segment(a) and _is_segment(b):  # the same line given in the other direction
        return all(abs(x - y) <= tol for x, y in zip(_flatten([a[1], a[0]]), fb))
    return False


def match_sets(found, expected, tol):
    """Order-independent matching of items (numbers or nested sequences) within ``tol`` (pure).

    Returns (missing expected items, extra found items).
    """
    remaining = list(found)
    missing = []
    for item in expected:
        for index, candidate in enumerate(remaining):
            if _same_item(candidate, item, tol):
                del remaining[index]
                break
        else:
            missing.append(item)
    return missing, remaining


def same_set(ctx, name, found, expected, *, tol=1e-3, required=False, weight=1.0):
    """Check two collections hold the same items within ``tol``, ignoring order."""
    missing, extra = match_sets(found, expected, tol)
    return ctx.check(name, not missing and not extra, weight=weight, required=required,
                     measured={"found": found, "missing": missing, "extra": extra}, expected=expected,
                     message=f"{len(missing)} missing, {len(extra)} extra (tol {tol})")


def dxf_geometry(drawing, layer=None, tol=1e-6):
    """Canonical lines, circles and arcs of a drawing (optionally one layer) plus the types of
    every other entity: {"lines", "circles", "arcs", "other": {type: n}, "flat"}."""
    primitives = [p for p, lay in drawing["primitives"] if layer is None or lay == layer]
    found = canonical(primitives, tol)
    other = {}
    for entity in drawing["entities"]:
        if (layer is None or entity["layer"] == layer) and entity["type"] not in DXF_GEOMETRY:
            other[entity["type"]] = other.get(entity["type"], 0) + 1
    if drawing.get("degenerate"):
        other["degenerate geometry"] = drawing["degenerate"]
    return {**found, "other": other, "flat": drawing["flat"]}


def dxf_counts(drawing, layer=None):
    """Raw entity counts by type (a POLYLINE with its vertices counts once), optionally for one layer."""
    counts = {}
    for entity in drawing["entities"]:
        if layer is None or entity["layer"] == layer:
            counts[entity["type"]] = counts.get(entity["type"], 0) + 1
    return counts


def dxf_layers(drawing):
    """{layer: {type: count}}."""
    layers = {}
    for entity in drawing["entities"]:
        bucket = layers.setdefault(entity["layer"], {})
        bucket[entity["type"]] = bucket.get(entity["type"], 0) + 1
    return layers


def dxf_entity_types(path):
    """Count every entity in the ENTITIES section of an ASCII DXF by type, VERTEX and SEQEND included."""
    counts = {}
    for entity in read_dxf(path)["entities"]:
        counts[entity["type"]] = counts.get(entity["type"], 0) + 1
        if entity["type"] == "POLYLINE":
            counts["VERTEX"] = counts.get("VERTEX", 0) + len(entity["vertices"])
    return counts


def _length(item):
    if item[0] == "line":
        return math.hypot(item[2][0] - item[1][0], item[2][1] - item[1][1])
    return math.radians(item[4] - item[3]) * item[2]


def _ends(item):
    if item[0] == "line":
        return [item[1], item[2]]
    if item[4] - item[3] >= 360.0 - 1e-9:
        return []
    return _arc_points(item[1] + (item[2], item[3], item[4]))


def _extent_points(item):
    if item[0] == "line":
        return [item[1], item[2]]
    _, (cx, cy), r, a0, a1 = item
    points = _arc_points((cx, cy, r, a0, a1))
    for quadrant in range(0, 720, 90):
        if a0 <= quadrant <= a1:
            points.append((cx + r * math.cos(math.radians(quadrant)), cy + r * math.sin(math.radians(quadrant))))
    return points


def outlines(drawing, layer=None, tol=1e-6):
    """Chain the drawing's geometry into connected outlines (pure).

    Returns [{"closed", "length", "min", "max", "segments"}]; an outline is
    closed when every joint joins exactly two segment ends (a circle is closed).
    """
    items = [p for p, lay in drawing["primitives"] if (layer is None or lay == layer) and _length(p) > tol]
    nodes, parent = [], list(range(len(items)))

    def node(point):
        for index, existing in enumerate(nodes):
            if math.hypot(point[0] - existing[0], point[1] - existing[1]) <= tol:
                return index
        nodes.append(point)
        return len(nodes) - 1

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    ends = [[node(p) for p in _ends(item)] for item in items]
    owner = {}
    for index, item_ends in enumerate(ends):
        for n in item_ends:
            if n in owner:
                parent[root(index)] = root(owner[n])
            owner.setdefault(n, index)
    groups = {}
    for index in range(len(items)):
        groups.setdefault(root(index), []).append(index)
    found = []
    for members in groups.values():
        degree = {}
        for index in members:
            for n in ends[index]:
                degree[n] = degree.get(n, 0) + 1
        points = [p for index in members for p in _extent_points(items[index])]
        found.append({"closed": all(d == 2 for d in degree.values()),
                      "length": sum(_length(items[i]) for i in members),
                      "min": [min(p[0] for p in points), min(p[1] for p in points)],
                      "max": [max(p[0] for p in points), max(p[1] for p in points)], "segments": len(members)})
    return sorted(found, key=lambda o: (o["min"], o["max"]))


def dxf_extents(drawing, layer=None):
    """[[xmin, ymin], [xmax, ymax]] of the drawing's geometry, or None when it has none."""
    points = [p for item, lay in drawing["primitives"] if layer is None or lay == layer for p in _extent_points(item)]
    if not points:
        return None
    return [[min(p[0] for p in points), min(p[1] for p in points)],
            [max(p[0] for p in points), max(p[1] for p in points)]]


def dxf_length(drawing, layer=None):
    """Total length of the drawing's lines and arcs (circles count their circumference)."""
    return sum(_length(item) for item, lay in drawing["primitives"] if layer is None or lay == layer)


def dxf_count_check(ctx, drawing, expected, *, layer=None, exact=False, name="entity_counts", required=False,
                    weight=1.0):
    """Check raw entity counts by type (``{"LINE": 4, "CIRCLE": 5}``), optionally on one layer.
    With ``exact`` no other entity type may be present."""
    counts = dxf_counts(drawing, layer)
    measured = counts if exact else {k: counts.get(k, 0) for k in expected}
    return ctx.check(name, measured == dict(expected), weight=weight, required=required, measured=measured,
                     expected=dict(expected), message=f"counts {measured}" + (f" on layer {layer}" if layer else ""))


def dxf_units_check(ctx, drawing, unit="mm", *, allow_missing=False, name="units", required=False, weight=1.0):
    """Check the drawing's $INSUNITS. ``allow_missing`` accepts a drawing that does not say."""
    measured = DXF_UNITS.get(drawing["units"], drawing["units"])
    ok = measured == unit or (allow_missing and drawing["units"] in (None, 0))
    return ctx.check(name, ok, weight=weight, required=required, measured=measured, expected=unit,
                     message=f"units {measured}, expected {unit}")


def dxf_closed_check(ctx, drawing, *, count=None, layer=None, tol=1e-6, name="closed_outlines", required=False,
                     weight=1.0):
    """Check every outline is closed (no open ends) and, with ``count``, how many there are."""
    found = outlines(drawing, layer, tol)
    open_count = sum(not o["closed"] for o in found)
    ok = bool(found) and not open_count and (count is None or len(found) == count)
    return ctx.check(name, ok, weight=weight, required=required,
                     measured={"outlines": len(found), "open": open_count}, expected={"outlines": count, "open": 0},
                     message=f"{len(found)} outline(s), {open_count} open")


def dxf_extents_check(ctx, drawing, min, max, *, tol=1e-3, layer=None, name="extents", required=False, weight=1.0):
    """Check the drawing's extents against expected min and max corners within ``tol``."""
    return ctx.measure(name, dxf_extents(drawing, layer), [list(min), list(max)], tol, required=required, weight=weight)


def _reference_geometry(reference, tol):
    if isinstance(reference, dict) and "entities" in reference:
        return dxf_geometry(reference, tol=tol)
    found = {"lines": [], "circles": [], "arcs": []}
    found.update({k: [tuple(map(tuple, v)) if k == "lines" else tuple(v) for v in vs]
                  for k, vs in reference.items() if k in found})
    return found


def dxf_compare(ctx, drawing, reference, *, tol=1e-3, layer=None, allow=(), name="matches_reference",
                required=False, weight=1.0):
    """Compare a drawing with a reference drawing (from ``read_dxf``) or a dict of
    {"lines": [[[x1, y1], [x2, y2]]], "circles": [[cx, cy, r]], "arcs": [[cx, cy, r, a0, a1]]}.

    Independent of entity order and of how outlines are split into segments or
    polylines. Records ``<name>`` (all reference geometry present, within
    ``tol``) and ``no_extra_entities`` (no other geometry, no other entity types
    than ``allow``, flat in XY).
    """
    found = dxf_geometry(drawing, layer, tol / 10)
    expected = _reference_geometry(reference, tol / 10)
    missing, extra = {}, {}
    for kind in ("lines", "circles", "arcs"):
        lost, more = match_sets(found[kind], expected[kind], tol)
        if lost:
            missing[kind] = lost
        if more:
            extra[kind] = more
    other = {k: v for k, v in found["other"].items() if k not in set(allow)}
    ok1 = ctx.check(name, not missing, weight=weight, required=required,
                    measured={k: found[k] for k in ("lines", "circles", "arcs")}, expected=expected,
                    detail={"missing": missing} if missing else None,
                    message=f"missing {sum(map(len, missing.values()))} reference element(s) (tol {tol})"
                    if missing else "all reference geometry present")
    problem = dict(extra, **({"other_entities": other} if other else {}), **({"flat": False} if not found["flat"] else {}))
    ok2 = ctx.check("no_extra_entities", not problem, weight=weight, required=required, measured=problem or None,
                    expected="nothing beyond the reference", message=f"extra: {_short(problem)}" if problem
                    else "no extra entities")
    return ok1 and ok2
