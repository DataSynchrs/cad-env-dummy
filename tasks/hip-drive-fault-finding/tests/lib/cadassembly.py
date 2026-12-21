"""Shared grader for assembly tasks: supplied parts placed into one FreeCAD document.

Packaged into a verifier at /tests/lib, next to cadcheck.py, when the task's verifier folder holds an assembly
spec (``assembly.json``). The task's ``grade.py`` is then two lines::

    import cadassembly
    cadassembly.main()

The spec is declarative (all lengths in mm, all positions in the assembly frame)::

    {"version": 1,
     "output": "assembly.FCStd",        the declared output
     "parts_dir": "input/parts",        the supplied STEP files, handed to the verifier through verifier.inputs
     "precision_mm": 0.05,              the finest step the inputs state
     "limit_mm": 0.05,                  placement limit, never under precision_mm
     "volume_rel": 0.002,               parts are recognised by volume within this fraction
     "parts": [
       {"name": "base", "file": "base.step", "fixed": true},
       {"name": "arm", "file": "arm.step", "placement": [[r11, r12, r13, tx], [r21, r22, r23, ty], [r31, r32, r33, tz]]},
       {"name": "wheel", ..., "spin": {"axis": [1, 0, 0], "point": [x, y, z]}},
       {"name": "cap", ..., "turns": [{"axis": [0, 0, 1], "point": [x, y, z], "angle": 180}]},
       {"name": "belt", ..., "play": {"axis": [1, 0, 0], "min": -0.4, "max": 0.6}},
       {"name": "bore_gear", ..., "mesh": "shaft_gear"},
       {"name": "planet", ..., "spin": {...}, "teeth": [{"mate": "ring", "play_deg": 0.25}]},
       {"name": "ball", ..., "ball": true, "spin": {"axis": [0, 0, 1], "point": [x, y, z]}}],
     "swap": [["pin_a", "pin_b"]]}

A fixed part must stay where its supplied file puts it. A placed part's ``placement`` is the rigid motion that
takes its supplied file to its assembled position; the verifier rebuilds every reference from the supplied files,
so no assembled geometry ships with it. The declared freedoms are the ways more than one answer is right:

- ``spin``: the part may turn freely about its own axis (``point`` defaults to its centre of mass);
- ``turns``: other orientations that are equally right (a part turned about ``axis`` through ``point``);
- ``play``: the part may sit anywhere from ``min`` to ``max`` along ``axis`` from its reference position;
- ``swap``: groups of identical parts, which may take each other's places.

A part with ``mesh`` (the name of another placed part) has teeth that engage that part's teeth, so its turn about
its own axis is fixed relative to its mate even though both spin: its check also needs it to reach into the mate,
as placed, no deeper than the design does plus ``interference_depth_mm``. That is judged only when the mate is in
place, and the pair is then left out of ``no_interference``, so a clocking error costs this part's check alone.

A part with ``teeth`` (a list of ``{"mate", "play_deg"}``; the mate may be a fixed part) is a gear that turns about
its ``spin`` axis and whose teeth meet each mate's teeth. It is judged like ``mesh`` (only when the mate is in place,
and the pair is then left out of ``no_interference``) but strictly: the two solids must not overlap at all (common
volume at most ``TEETH_OVERLAP_MM3``), and with ``play_deg`` (backlash) they must not overlap either when the gear is
turned that many degrees each way about its spin axis, the mate held. Without ``play_deg`` this only asks that
meshing teeth do not overlap.

A part with ``ball`` is a sphere: every orientation of it is the same part, so only its centre is compared (with
``spin``, the centre's height along and distance from the spin axis, so a ball may sit anywhere round its raceway).

Checks. Required: ``valid_shapes`` (every visible solid closed, with volume) and
``fixed_parts_in_place``. Scored: ``parts_identified`` (each part found by its volume, in the right number, and
no unknown solids); a missing
or unreadable output is cadcheck's ``outputs``/``candidate`` check. Then one scored check per placed part, named
after the part, so a single misplaced part fails exactly one check and ``score`` is the share of placed parts in
place (unless ``groups`` carry the weight instead; see below). A part is in place when its vertices lie within
``limit_mm`` of the reference's vertices, both ways
(Hausdorff distance; when the vertex counts differ, every vertex of the one with fewer lies within the limit of a
vertex of the other) and its centre of mass lies within the limit of the reference's as well, which catches a
sideways shift of a turned solid whose vertices all sit on one seam line. A freely turning part is compared by each vertex's height along and distance from its axis,
which ignores the turn; a part with play is first moved back along its axis by the measured offset, which must lie
within the declared range (widened by the limit). Identical parts are matched to places so as to place the most.

Optional keys:

- ``joint_turns``: ``[{"parts": [names of one swap group], "options": [[turn or null per part], ...]}]``, for
  identical parts that may be turned only in certain combinations (a stack whose boards clash when turned one
  by one). The parts are graded against the reference and against each option, and the best combination counts.
- ``joint_moves``: ``[{"parts": [names], "options": [{name: [x, y, z], ...}, ...]}]``, for parts on one shaft
  that may stack in more than one order (a spacer on either side of a pulley): each option moves some of the
  parts by the given vectors from their reference positions, all together. The parts are graded against the
  reference and against each option, and the option that places the most of them counts.
- ``groups``: ``{"name": {"parts": [...], "weight": w}}``, one scored check per sub-assembly that passes when
  every listed part is in place; with ``"rides": [ride names]`` the listed ``rides`` checks must pass too. To
  score whole sub-systems rather than parts, give every part and ride weight 0 and the groups the weight: a
  sub-system then earns its weight only when it is complete. The per-part checks keep their pass flags and
  measured errors, and ``parts_in_place`` (weight 0) always reports the share of placed parts in place.
- ``rides``: ``[{"name": check, "belt": part, "pulleys": [parts], "axis": [x, y, z], "point": [x, y, z],
  "weight": w}]``, one scored check per toothed belt (``axis`` and ``point``: the pulleys' axis in the reference):
  it passes when the belt and its pulleys are present and, for every pulley it wraps, the belt touches the pulley
  as placed and the belt's width, measured along that pulley's own axis, lies within the pulley's toothed width
  (see ``tooth_span``). The belt is judged against the pulleys wherever they were put, so a belt may sit anywhere
  along the teeth its pulleys share, and a misplaced pulley costs only its own check when the belt still rides on
  it.
- ``identified_weight`` and ``interference_weight``: the weights of ``parts_identified`` and ``no_interference``
  (default 1).
- ``interference_depth_mm`` (with ``interference_depth_allow``, ``{"a+b": mm}`` by part or kind name): the
  ``no_interference`` check fails when two of the solids present overlap deeper (see ``overlap_depth``) than the
  design's own overlap of those two parts plus ``interference_depth_mm``. Missing parts are not held against it
  (they fail their own checks); instead its weight is ``interference_weight`` times the share of placed parts in
  place, so an unfinished but clean assembly earns it in proportion to what is in place and an empty one earns
  nothing. The older ``interference_mm3`` (with ``interference_allow`` in mm3) limits the overlap's volume instead
  and needs every part present.

The module imports FreeCAD only inside functions, so ``check_spec`` and ``freedoms`` work in plain Python.
"""

import itertools
import json
import math
from pathlib import PurePosixPath
import re

SPEC_NAME = "assembly.json"
NAME = re.compile(r"[a-z][a-z0-9_]{0,47}")
RESERVED = {"outputs", "candidate", "valid_shapes", "part_count", "parts_identified", "fixed_parts_in_place",
            "no_interference", "parts_in_place"}
STEP_SUFFIXES = {".step", ".stp"}
MAX_PERMUTATION = 6  # identical parts per group tried in every order; larger groups are matched greedily
KEYS = {"version", "output", "parts_dir", "precision_mm", "limit_mm", "volume_rel", "parts", "swap",
        "interference_mm3", "identified_weight", "interference_allow", "interference_depth_mm",
        "interference_depth_allow", "interference_weight", "joint_turns", "joint_moves", "groups", "rides"}
PART_KEYS = {"name", "file", "fixed", "placement", "spin", "turns", "play", "weight", "mesh", "teeth", "ball"}
TEETH_OVERLAP_MM3 = 0.01  # gears whose common volume is above this overlap (exact solids that only touch give 0)


class SpecError(ValueError):
    pass


# --------------------------------------------------------------------------- the spec (plain Python)


def _number(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise SpecError(f"{what} must be a finite number")
    return float(value)


def _vector(value, what):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise SpecError(f"{what} must be three numbers")
    return [_number(v, what) for v in value]


def _unit(value, what):
    v = _vector(value, what)
    length = math.sqrt(sum(c * c for c in v))
    if length < 1e-9:
        raise SpecError(f"{what} must not be zero")
    return [c / length for c in v]


def _placement(value, what):
    if not isinstance(value, (list, tuple)) or len(value) != 3 or any(
            not isinstance(row, (list, tuple)) or len(row) != 4 for row in value):
        raise SpecError(f"{what} must be a 3 x 4 matrix (rotation and translation)")
    m = [[_number(x, what) for x in row] for row in value]
    r = [row[:3] for row in m]
    for i in range(3):
        for j in range(3):
            dot = sum(r[i][k] * r[j][k] for k in range(3))
            if abs(dot - (1.0 if i == j else 0.0)) > 1e-6:
                raise SpecError(f"{what} is not a rotation (rows not orthonormal)")
    det = (r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1]) - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
           + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0]))
    if det < 0:
        raise SpecError(f"{what} is a reflection; only rotations and translations are allowed")
    return m


def check_spec(spec):
    """The spec with vectors normalised; raises SpecError on anything malformed."""
    if not isinstance(spec, dict) or set(spec) - KEYS:
        raise SpecError(f"the spec must be an object with keys from {sorted(KEYS)}")
    if spec.get("version") != 1:
        raise SpecError("version must be 1")
    output = spec.get("output")
    if not isinstance(output, str) or not output.endswith(".FCStd") or "/" in output:
        raise SpecError("output must be a file name ending in .FCStd")
    parts_dir = spec.get("parts_dir")
    if not isinstance(parts_dir, str) or not parts_dir or PurePosixPath(parts_dir).is_absolute() or ".." in parts_dir:
        raise SpecError("parts_dir must be a relative folder (a verifier input)")
    precision = _number(spec.get("precision_mm"), "precision_mm")
    limit = _number(spec.get("limit_mm"), "limit_mm")
    if precision <= 0 or limit < precision:
        raise SpecError(f"limit_mm ({limit}) must not be under precision_mm ({precision})")
    volume_rel = _number(spec.get("volume_rel", 0.002), "volume_rel")
    if not 0 < volume_rel <= 0.05:
        raise SpecError("volume_rel must be above 0 and at most 0.05")
    parts = spec.get("parts")
    if not isinstance(parts, list) or not parts:
        raise SpecError("parts must be a non-empty list")
    out_parts, names = [], set()
    for index, part in enumerate(parts):
        where = f"parts[{index}]"
        if not isinstance(part, dict) or set(part) - PART_KEYS:
            raise SpecError(f"{where} must be an object with keys from {sorted(PART_KEYS)}")
        name = part.get("name")
        if not isinstance(name, str) or not NAME.fullmatch(name) or name in RESERVED:
            raise SpecError(f"{where}: name must be lowercase letters, digits and _ (starting with a letter) "
                            f"and not one of {sorted(RESERVED)}")
        if name in names:
            raise SpecError(f"part name {name} is used twice")
        names.add(name)
        where = f"part {name}"
        file = part.get("file")
        if not isinstance(file, str) or "/" in file or PurePosixPath(file).suffix.lower() not in STEP_SUFFIXES:
            raise SpecError(f"{where}: file must be a STEP file name in parts_dir")
        fixed = part.get("fixed", False)
        if not isinstance(fixed, bool):
            raise SpecError(f"{where}: fixed must be true or false")
        item = {"name": name, "file": file}
        if fixed:
            if set(part) & {"placement", "spin", "turns", "play", "mesh", "teeth", "ball"}:
                raise SpecError(f"{where}: a fixed part has no placement and no freedoms")
            item["fixed"] = True
            out_parts.append(item)
            continue
        item["placement"] = _placement(part.get("placement"), f"{where}: placement")
        if "spin" in part:
            spin = part["spin"]
            if not isinstance(spin, dict) or set(spin) - {"axis", "point"}:
                raise SpecError(f"{where}: spin must be {{axis, point}}")
            item["spin"] = {"axis": _unit(spin.get("axis"), f"{where}: spin axis")}
            if spin.get("point") is not None:
                item["spin"]["point"] = _vector(spin["point"], f"{where}: spin point")
        if "turns" in part:
            turns = part["turns"]
            if not isinstance(turns, list) or not turns:
                raise SpecError(f"{where}: turns must be a non-empty list")
            item["turns"] = []
            for k, turn in enumerate(turns):
                if not isinstance(turn, dict) or set(turn) - {"axis", "point", "angle"}:
                    raise SpecError(f"{where}: turns[{k}] must be {{axis, point, angle}}")
                angle = _number(turn.get("angle"), f"{where}: turns[{k}] angle")
                if abs(math.remainder(angle, 360)) < 1e-6:
                    raise SpecError(f"{where}: turns[{k}] angle must not be a whole turn")
                entry = {"axis": _unit(turn.get("axis"), f"{where}: turns[{k}] axis"), "angle": angle}
                if turn.get("point") is not None:
                    entry["point"] = _vector(turn["point"], f"{where}: turns[{k}] point")
                item["turns"].append(entry)
        if "play" in part:
            play = part["play"]
            if not isinstance(play, dict) or set(play) != {"axis", "min", "max"}:
                raise SpecError(f"{where}: play must be {{axis, min, max}}")
            low, high = _number(play["min"], f"{where}: play min"), _number(play["max"], f"{where}: play max")
            if not low <= 0 <= high or high - low <= 0:
                raise SpecError(f"{where}: play needs min <= 0 <= max and min < max")
            item["play"] = {"axis": _unit(play["axis"], f"{where}: play axis"), "min": low, "max": high}
        if "mesh" in part:
            if not isinstance(part["mesh"], str) or part["mesh"] == name:
                raise SpecError(f"{where}: mesh must name another placed part")
            item["mesh"] = part["mesh"]
        if "teeth" in part:
            teeth = part["teeth"]
            if not isinstance(teeth, list) or not teeth or "spin" not in part:
                raise SpecError(f"{where}: teeth must be a non-empty list, on a part with spin")
            item["teeth"] = []
            for k, entry in enumerate(teeth):
                if (not isinstance(entry, dict) or not {"mate"} <= set(entry) <= {"mate", "play_deg"}
                        or not isinstance(entry["mate"], str) or entry["mate"] == name):
                    raise SpecError(f"{where}: teeth[{k}] must be {{mate: another part, play_deg (optional)}}")
                play = _number(entry.get("play_deg", 0.0), f"{where}: teeth[{k}] play_deg")
                if not 0 <= play < 30:
                    raise SpecError(f"{where}: teeth[{k}] play_deg must be from 0 to under 30")
                item["teeth"].append({"mate": entry["mate"], "play_deg": play})
        if "ball" in part:
            if part["ball"] is not True:
                raise SpecError(f"{where}: ball must be true when given")
            item["ball"] = True
        if "weight" in part:
            item["weight"] = _number(part["weight"], f"{where}: weight")
            if item["weight"] < 0:
                raise SpecError(f"{where}: weight must not be negative")
        out_parts.append(item)
    placed = {p["name"]: p for p in out_parts if not p.get("fixed")}
    if not placed:
        raise SpecError("at least one part must be placed (not fixed)")
    for p in placed.values():
        if "mesh" in p and p["mesh"] not in placed:
            raise SpecError(f"part {p['name']}: mesh must name another placed part")
        for entry in p.get("teeth", []):
            if entry["mate"] not in names:
                raise SpecError(f"part {p['name']}: teeth mate {entry['mate']} is not a part")
    swap = spec.get("swap", [])
    if not isinstance(swap, list):
        raise SpecError("swap must be a list of groups")
    grouped = {}
    for k, group in enumerate(swap):
        if not isinstance(group, list) or len(group) < 2 or any(g not in placed for g in group):
            raise SpecError(f"swap[{k}] must list two or more placed parts")
        for g in group:
            if g in grouped:
                raise SpecError(f"part {g} is in two swap groups")
            grouped[g] = k
        if len({placed[g]["file"] for g in group}) != 1:
            raise SpecError(f"swap[{k}]: identical parts come from one supplied file")
    by_file = {}
    for p in placed.values():
        by_file.setdefault(p["file"], []).append(p["name"])
    for file, users in by_file.items():
        groups_of = {grouped.get(u) for u in users}
        if len(users) > 1 and (None in groups_of or len(groups_of) != 1):
            raise SpecError(f"parts {users} are the same supplied file {file}: declare them one swap group")
    out = {"version": 1, "output": output, "parts_dir": parts_dir.rstrip("/"), "precision_mm": precision,
           "limit_mm": limit, "volume_rel": volume_rel, "parts": out_parts, "swap": [list(g) for g in swap]}
    for key in ("interference_mm3", "identified_weight", "interference_depth_mm", "interference_weight"):
        if key in spec:
            out[key] = _number(spec[key], key)
            if out[key] < 0:
                raise SpecError(f"{key} must not be negative")
    if "interference_allow" in spec:   # {"a+b": mm3}: overlaps the source model itself has between two parts
        out["interference_allow"] = {str(k): _number(v, k) for k, v in spec["interference_allow"].items()}
    if "interference_depth_allow" in spec:   # {"a+b": mm}: overlap depths the source model itself has
        out["interference_depth_allow"] = {str(k): _number(v, k) for k, v in spec["interference_depth_allow"].items()}
    out["joint_turns"] = []
    for k, joint in enumerate(spec.get("joint_turns", [])):
        where = f"joint_turns[{k}]"
        if not isinstance(joint, dict) or set(joint) != {"parts", "options"}:
            raise SpecError(f"{where} must be {{parts, options}}")
        members = joint["parts"]
        group = next((g for g in out["swap"] if set(g) == set(members)), None)
        if group is None and not (len(members) == 1 and members[0] in placed and members[0] not in grouped):
            raise SpecError(f"{where}: parts must be one swap group (or one part outside any group)")
        if any(placed[m].get("turns") for m in members):
            raise SpecError(f"{where}: a part with joint turns declares no turns of its own")
        options = []
        for j, option in enumerate(joint["options"]):
            if not isinstance(option, list) or len(option) != len(members):
                raise SpecError(f"{where}: options[{j}] must give one turn (or null) per part")
            row = []
            for turn in option:
                if turn is None:
                    row.append(None)
                    continue
                if not isinstance(turn, dict) or set(turn) != {"axis", "point", "angle"}:
                    raise SpecError(f"{where}: options[{j}]: a turn is {{axis, point, angle}}")
                row.append({"axis": _unit(turn["axis"], where), "point": _vector(turn["point"], where),
                            "angle": _number(turn["angle"], where)})
            options.append(row)
        if not options:
            raise SpecError(f"{where}: options must not be empty")
        out["joint_turns"].append({"parts": list(members), "options": options})
    out["joint_moves"] = []
    moved_once = set()
    for k, joint in enumerate(spec.get("joint_moves", [])):
        where = f"joint_moves[{k}]"
        if not isinstance(joint, dict) or set(joint) != {"parts", "options"}:
            raise SpecError(f"{where} must be {{parts, options}}")
        members = joint["parts"]
        if not isinstance(members, list) or not members or any(m not in placed for m in members):
            raise SpecError(f"{where}: parts must be placed parts")
        if moved_once & set(members):
            raise SpecError(f"{where}: a part may be in one joint_moves group only")
        moved_once |= set(members)
        options = []
        for j, option in enumerate(joint.get("options") or []):
            if not isinstance(option, dict) or not option or set(option) - set(members):
                raise SpecError(f"{where}: options[{j}] must map some of its parts to a move [x, y, z]")
            options.append({m: _vector(v, f"{where}: options[{j}] {m}") for m, v in option.items()})
        if not options:
            raise SpecError(f"{where}: options must not be empty")
        out["joint_moves"].append({"parts": list(members), "options": options})
    out["rides"] = []
    taken = set(placed) | set(spec.get("groups", {}))
    for k, ride in enumerate(spec.get("rides", [])):
        where = f"rides[{k}]"
        if not isinstance(ride, dict) or set(ride) != {"name", "belt", "pulleys", "axis", "point", "weight"}:
            raise SpecError(f"{where} must be {{name, belt, pulleys, axis, point, weight}}")
        name = ride["name"]
        if not isinstance(name, str) or not NAME.fullmatch(name) or name in RESERVED or name in taken:
            raise SpecError(f"{where}: name {name!r} must be a new lowercase name")
        taken.add(name)
        if ride["belt"] not in placed or not ride["pulleys"] or any(p not in placed for p in ride["pulleys"]):
            raise SpecError(f"{where}: belt and pulleys must be placed parts")
        out["rides"].append({"name": name, "belt": ride["belt"], "pulleys": list(ride["pulleys"]),
                             "axis": _unit(ride["axis"], where), "point": _vector(ride["point"], where),
                             "weight": _number(ride["weight"], where)})
    out["groups"] = {}
    rides = {r["name"] for r in out["rides"]}
    for name, group in spec.get("groups", {}).items():
        if not isinstance(name, str) or not NAME.fullmatch(name) or name in RESERVED or name in placed:
            raise SpecError(f"group name {name!r} must be a new lowercase name")
        if (not isinstance(group, dict) or not {"parts", "weight"} <= set(group) <= {"parts", "rides", "weight"}
                or not group["parts"] or any(p not in placed for p in group["parts"])
                or any(r not in rides for r in group.get("rides", []))):
            raise SpecError(f"group {name} must be {{parts: placed part names, rides: ride names (optional), weight}}")
        weight = _number(group["weight"], name)
        if weight < 0:
            raise SpecError(f"group {name}: weight must not be negative")
        out["groups"][name] = {"parts": list(group["parts"]), "rides": list(group.get("rides", [])), "weight": weight}
    return out


def freedoms(spec):
    """Every declared freedom as (id, description). A task needs a passing alternative answer for each."""
    out = []
    for part in spec["parts"]:
        name = part["name"]
        if "spin" in part:
            out.append((f"spin:{name}", f"{name} turns freely about its axis"))
        for k, turn in enumerate(part.get("turns", [])):
            out.append((f"turn:{name}:{k + 1}", f"{name} turned {turn['angle']:g} deg is also right"))
        if "play" in part:
            out.append((f"play:{name}", f"{name} may sit {part['play']['min']:+g}..{part['play']['max']:+g} mm "
                                        "along its axis"))
    for group in spec.get("swap", []):
        out.append((f"swap:{group[0]}", f"identical parts {', '.join(group)} may take each other's places"))
    for ride in spec.get("rides", []):
        out.append((f"ride:{ride['belt']}", f"{ride['belt']} anywhere along the teeth it shares with "
                                            f"{', '.join(ride['pulleys'])}"))
    for joint in spec.get("joint_turns", []):
        for k, _ in enumerate(joint["options"]):
            out.append((f"joint:{joint['parts'][0]}:{k + 1}", f"{', '.join(joint['parts'])} in turned combination {k + 1}"))
    return out


def load_spec(path):
    with open(path, encoding="utf-8") as stream:
        return check_spec(json.load(stream))


# --------------------------------------------------------------------------- geometry (FreeCAD)


def _matrix(rows):
    import FreeCAD as App
    return App.Matrix(*rows[0], *rows[1], *rows[2], 0, 0, 0, 1)


def as_solid(shape):
    return shape.Solids[0] if len(shape.Solids) == 1 else shape


def reference_shape(part, supplied):
    """The part in its assembled position, rebuilt from its supplied shape."""
    if part.get("fixed"):
        return supplied.copy()
    return supplied.transformed(_matrix(part["placement"]))


def turned(shape, axis, angle, point=None):
    import FreeCAD as App
    out = shape.copy()
    out.rotate(App.Vector(*point) if point is not None else shape.CenterOfMass, App.Vector(*axis), angle)
    return out


def points(shape):
    import numpy
    return numpy.array([[v.X, v.Y, v.Z] for v in shape.Vertexes], float).reshape(-1, 3)


def _directed(p, q):
    """Largest distance from a point of p to its nearest point of q (rows of coordinates)."""
    import numpy
    if not len(p):
        return 0.0
    if not len(q):
        return math.inf
    step = max(1, 2_000_000 // len(q))
    worst = 0.0
    for i in range(0, len(p), step):
        chunk = p[i:i + step]
        d = ((chunk[:, None, :] - q[None, :, :]) ** 2).sum(axis=2).min(axis=1).max()
        worst = max(worst, float(d))
    return math.sqrt(worst)


def vertex_error(p, q):
    """(distance, method): Hausdorff distance between two vertex sets, or with unequal counts the farthest
    vertex of the smaller set from the larger one."""
    if len(p) == len(q):
        return max(_directed(p, q), _directed(q, p)), "vertex"
    small, large = (p, q) if len(p) < len(q) else (q, p)
    return _directed(small, large), "vertex-subset"


def _signature(pts, point, axis):
    """Each vertex as (height along the axis, distance from it): unchanged by a turn about the axis."""
    import numpy
    d = pts - numpy.asarray(point, float)
    a = numpy.asarray(axis, float)
    h = d @ a
    r = numpy.sqrt(numpy.maximum((d * d).sum(axis=1) - h * h, 0.0))
    return numpy.stack([h, r], axis=1)


def _options(part, reference):
    """(shape, spin axis, spin point) for the reference and every declared equally-right turn of it."""
    import FreeCAD as App
    centre = reference.CenterOfMass
    spin = part.get("spin")
    axis = spin["axis"] if spin else None
    point = (spin.get("point") or [centre.x, centre.y, centre.z]) if spin else None
    out = [(reference, axis, point)]
    for turn in part.get("turns", []):
        pivot = turn.get("point") or [centre.x, centre.y, centre.z]
        shape = turned(reference, turn["axis"], turn["angle"], pivot)
        if spin:
            rotation = App.Rotation(App.Vector(*turn["axis"]), turn["angle"])
            new_axis = rotation.multVec(App.Vector(*axis))
            new_point = rotation.multVec(App.Vector(*point) - App.Vector(*pivot)) + App.Vector(*pivot)
            out.append((shape, [new_axis.x, new_axis.y, new_axis.z], [new_point.x, new_point.y, new_point.z]))
        else:
            out.append((shape, None, None))
    return out


def _moved(part, reference, move):
    """(part spec, reference shape) with the reference and the points of its freedoms moved by ``move``."""
    import FreeCAD as App
    v = App.Vector(*move)
    shape = reference.copy()
    shape.translate(v)
    part = dict(part)
    if part.get("spin") and part["spin"].get("point") is not None:
        part["spin"] = dict(part["spin"], point=[c + m for c, m in zip(part["spin"]["point"], move)])
    if part.get("turns"):
        part["turns"] = [dict(t, point=[c + m for c, m in zip(t["point"], move)]) if t.get("point") is not None else t
                         for t in part["turns"]]
    return part, shape


def part_error(part, candidate, reference, limit):
    """How far ``candidate`` is from the part's assembled position, with the part's freedoms allowed."""
    import numpy
    cand = points(candidate)
    shift, play_ok = None, True
    play = part.get("play")
    if play:
        axis = numpy.asarray(play["axis"], float)
        c, r = candidate.CenterOfMass, reference.CenterOfMass
        shift = float(numpy.dot([c.x - r.x, c.y - r.y, c.z - r.z], axis))
        play_ok = play["min"] - limit <= shift <= play["max"] + limit
        cand = cand - shift * axis
    centre = candidate.CenterOfMass
    centre = numpy.array([[centre.x, centre.y, centre.z]], float) - (shift * axis if play else 0.0)
    best = None
    for option, (shape, axis, point) in enumerate(_options(part, reference)):
        ref = points(shape)
        ref_centre = shape.CenterOfMass
        ref_centre = numpy.array([[ref_centre.x, ref_centre.y, ref_centre.z]], float)
        if axis is not None:
            error, method = vertex_error(_signature(cand, point, axis), _signature(ref, point, axis))
            method = "turn-free " + method
            centre_error = float(numpy.linalg.norm(_signature(centre, point, axis) - _signature(ref_centre, point, axis)))
        else:
            error, method = vertex_error(cand, ref)
            centre_error = float(numpy.linalg.norm(centre - ref_centre))
        # The centre of mass must agree too. A turned solid can have all its vertices on one seam line, and a
        # sideways shift of d then moves them only about d^2 / 2r from the axis, far less than d.
        if part.get("ball"):     # a sphere: only its centre counts
            error, method = centre_error, ("turn-free " if axis is not None else "") + "centre"
        elif centre_error > error:
            error, method = centre_error, method + "+centre"
        if best is None or error < best["error"]:
            best = {"error": error, "method": method, "orientation": option}
    best.update(axial_shift=shift, play_ok=play_ok, ok=best["error"] <= limit and play_ok)
    return best


# --------------------------------------------------------------------------- grading


def _volume(shape):
    return sum(s.Volume for s in shape.Solids) if shape.Solids else shape.Volume


def _classes(parts, volumes, rel):
    """Groups of part names whose supplied volumes agree within ``rel`` (parts the volume cannot tell apart)."""
    groups = []
    for part in parts:
        v = volumes[part["file"]]
        for group in groups:
            if any(abs(v - volumes[p["file"]]) <= rel * max(v, volumes[p["file"]]) for p in group):
                group.append(part)
                break
        else:
            groups.append([part])
    return groups


def _assign(members, solids, results):
    """Best order of ``solids`` over ``members``: fewest fixed parts out of place, then fewest placed parts, then
    the least total distance. ``results(part, solid)`` is cached by the caller."""
    def cost(order):
        fixed = placed = 0
        total = 0.0
        for part, solid in zip(members, order):
            r = results(part, solid)
            if not r["ok"]:
                fixed += bool(part.get("fixed"))
                placed += not part.get("fixed")
            total += min(r["error"], 1e9)
        return fixed, placed, total
    if len(members) <= MAX_PERMUTATION:
        best = min(itertools.permutations(range(len(solids))), key=lambda o: cost([solids[i] for i in o]))
        return [solids[i] for i in best]
    left, order = list(range(len(solids))), []
    for part in members:  # greedy for large groups of identical parts
        pick = min(left, key=lambda i: (not results(part, solids[i])["ok"], results(part, solids[i])["error"]))
        left.remove(pick)
        order.append(solids[pick])
    return order


def _kind(name):
    """A part name without its instance number (screw_3 -> screw), for allowances that hold per kind."""
    return re.sub(r"_\d+$", "", name)


def grade_shapes(ctx, spec, shapes, supplied):
    """Record every check for the visible ``shapes`` of a candidate. ``supplied`` maps file name to shape."""
    import cadcheck as cc
    limit, rel = spec["limit_mm"], spec["volume_rel"]
    solids, loose, problems = [], 0, []
    for shape in shapes:
        for leaf in shape.Solids:
            solids.append(leaf)
        loose += sum(1 for _ in shape.Faces) - sum(len(s.Faces) for s in shape.Solids)
    for index, solid in enumerate(solids):
        # Closed with volume is enough: moving an exact solid by an arbitrary rotation can leave tolerance
        # flags that make isValid() false without changing the geometry.
        if any(not s.isClosed() for s in solid.Shells) or solid.Volume <= 0:
            problems.append(f"solid {index + 1} is open or has no volume")
    ctx.require("valid_shapes", not problems, measured={"solids": len(solids), "loose_faces": loose},
                expected="every solid valid and closed, with volume",
                message="; ".join(problems)[:400] or f"{len(solids)} valid solid(s)")
    parts = spec["parts"]

    volumes = {file: _volume(shape) for file, shape in supplied.items()}
    classes = _classes(parts, volumes, rel)
    pools, unknown = [[] for _ in classes], []
    for solid in solids:
        v = solid.Volume
        near = [(abs(v - volumes[g[0]["file"]]) / volumes[g[0]["file"]], k) for k, g in enumerate(classes)
                if any(abs(v - volumes[p["file"]]) <= rel * volumes[p["file"]] for p in g)]
        (pools[min(near)[1]] if near else unknown).append(solid)
    wrong = {"+".join(p["name"] for p in g): (len(pool), len(g)) for g, pool in zip(classes, pools)
             if len(pool) != len(g)}
    ctx.check("parts_identified", not wrong and not unknown, weight=spec.get("identified_weight", 1.0),
                measured={"unrecognised_volumes": [round(s.Volume, 3) for s in unknown],
                          "counts": {k: v[0] for k, v in wrong.items()}},
                expected={"volumes": {p["name"]: round(volumes[p["file"]], 3) for p in parts}, "volume_rel": rel},
                message=("every part found by its volume" if not wrong and not unknown else
                         f"parts changed or missing: found/expected {wrong}"
                         + (f"; {len(unknown)} solid(s) match no part" if unknown else "")))

    references = {p["name"]: reference_shape(p, supplied[p["file"]]) for p in parts}
    cache = {}

    def results(part, solid):
        key = (part["name"], id(solid))
        if solid is None:
            return {"ok": False, "error": math.inf, "method": "missing", "orientation": 0, "axial_shift": None}
        if key not in cache:
            cache[key] = part_error(part, solid, references[part["name"]], limit)
        return cache[key]

    joints = {frozenset(j["parts"]): j for j in spec.get("joint_turns", [])}

    def option_results(joint, k):
        """results() with the parts of ``joint`` held to their turns in option ``k`` (0: as in the reference)."""
        turns = dict(zip(joint["parts"], [None] * len(joint["parts"]) if k == 0 else joint["options"][k - 1]))

        def inner(part, solid):
            key = (part["name"], id(solid), "joint", k)
            if solid is None:
                return results(part, None)
            if key not in cache:
                turn = turns[part["name"]]
                reference = references[part["name"]]
                if turn is not None:
                    reference = turned(reference, turn["axis"], turn["angle"], turn["point"])
                cache[key] = part_error(part, solid, reference, limit)
                cache[key]["joint_option"] = k
            return cache[key]
        return inner

    def assignment_cost(members, order, judge):
        out = [judge(p, s_) for p, s_ in zip(members, order)]
        return (sum(not r["ok"] for r in out), sum(min(r["error"], 1e9) for r in out))

    chosen, placed = {}, {}
    for members, pool in zip(classes, pools):
        pool = pool + [None] * max(0, len(members) - len(pool))   # a missing part fails only its own check
        judge = results
        joint = joints.get(frozenset(p["name"] for p in members))
        if joint:   # parts that are right only in certain combinations of turns: take the best combination
            best = None
            for k in range(len(joint["options"]) + 1):
                candidate = option_results(joint, k)
                order = _assign(members, pool, candidate)
                cost = assignment_cost(members, order, candidate)
                if best is None or cost < best[0]:
                    best = (cost, candidate, order)
            _, judge, order = best
        else:
            order = _assign(members, pool, results)
        for part, solid in zip(members, order):
            chosen[part["name"]] = judge(part, solid)
            placed[part["name"]] = solid
    by_name = {p["name"]: p for p in parts}
    for joint in spec.get("joint_moves", []):   # stack rearrangements: each option's moves taken together
        best = None
        for k in range(len(joint["options"]) + 1):
            moves = joint["options"][k - 1] if k else {}
            out = {}
            for name in joint["parts"]:
                solid = placed.get(name)
                if solid is None or name not in moves:
                    out[name] = chosen[name]
                    continue
                key = (name, id(solid), "move", k)
                if key not in cache:
                    part, reference = _moved(by_name[name], references[name], moves[name])
                    cache[key] = dict(part_error(part, solid, reference, limit), joint_move=k)
                out[name] = cache[key]
            cost = (sum(not r["ok"] for r in out.values()), sum(min(r["error"], 1e9) for r in out.values()))
            if best is None or cost < best[0]:
                best = (cost, out)
        chosen.update(best[1])
    meshed = _meshes(spec, parts, chosen, placed) | _teeth(parts, chosen, placed)
    fixed = [p["name"] for p in parts if p.get("fixed")]
    moved = {n: round(chosen[n]["error"], 4) for n in fixed if not chosen[n]["ok"]}
    ctx.check("fixed_parts_in_place", not moved, required=True,
              measured={n: round(chosen[n]["error"], 4) for n in fixed}, expected={"tol": limit},
              message=("no fixed parts" if not fixed else "fixed parts where supplied" if not moved
                       else f"moved: {moved} mm (they must stay where supplied)"))
    for part in parts:
        if part.get("fixed"):
            continue
        r = chosen[part["name"]]
        text = (f"{r['error']:.4f} mm from the assembled position ({r['method']}), limit {limit:g}"
                if r["method"] != "missing" else "not found in the output (no solid with this part's volume)")
        if r["axial_shift"] is not None:
            play = part["play"]
            text += f"; {r['axial_shift']:+.3f} mm along its axis, allowed {play['min']:+g}..{play['max']:+g}"
        if r["orientation"]:
            text += f"; matches declared turn {r['orientation']}"
        if r.get("mesh"):
            text += (f"; reaches {r['mesh']['depth_mm']:.3f} mm into {part['mesh']} as placed, allowed "
                     f"{r['mesh']['allowed_mm']:.3f} (teeth not meshed)" if not r["mesh"]["ok"] else
                     f"; meshes with {part['mesh']}")
        for t in r.get("teeth", []):
            text += (f"; teeth clear of {t['mate']}" + (f" with {t['play_deg']:g} deg play each way" if t["play_deg"]
                                                        else "") if t["ok"] else
                     f"; teeth overlap {t['mate']} (mm3 at each turn tried: {t['overlap_mm3']})")
        expected = {"tol": limit}
        if "play" in part:
            expected["play"] = [part["play"]["min"], part["play"]["max"]]
        ctx.check(part["name"], r["ok"], weight=part.get("weight", 1.0),
                  measured={"error": r["error"], "method": r["method"], "axial_shift": r["axial_shift"],
                            "orientation": r["orientation"], **({"mesh": r["mesh"]} if r.get("mesh") else {}),
                            **({"teeth": r["teeth"]} if r.get("teeth") else {})},
                  expected=expected, message=text)
    movable = [p["name"] for p in parts if not p.get("fixed")]
    in_place = [n for n in movable if chosen[n]["ok"]]
    ctx.check("parts_in_place", len(in_place) == len(movable), weight=0.0,
              measured={"share": round(len(in_place) / len(movable), 6), "in_place": len(in_place)},
              expected={"placed_parts": len(movable)},
              message=f"{len(in_place)} of {len(movable)} placed parts in place")
    ridden = _rides(ctx, spec, placed) if spec.get("rides") else {}
    for name, group in spec.get("groups", {}).items():
        missing = [p for p in group["parts"] if not chosen[p]["ok"]]
        off = [r for r in group.get("rides", []) if not ridden[r]]
        listed = ", ".join(group["parts"] + group.get("rides", []))
        ctx.check(name, not missing and not off, weight=group["weight"],
                  measured={"out_of_place": missing, **({"rides_failed": off} if group.get("rides") else {})},
                  expected={"in_place": group["parts"], **({"rides": group["rides"]} if group.get("rides") else {})},
                  message=("complete: " + listed) if not missing and not off
                  else "incomplete: " + "; ".join(x for x in ("not in place: " + ", ".join(missing) if missing else "",
                                                             "belt off: " + ", ".join(off) if off else "") if x))
    if "interference_depth_mm" in spec:
        _interference_depth(ctx, spec, parts, chosen, placed, meshed)
    elif "interference_mm3" in spec:
        limit_v = spec["interference_mm3"]
        found = [(n, s) for n, s in placed.items() if s is not None]
        clashes = {}
        for (a, sa), (b, sb) in itertools.combinations(found, 2):
            if not sa.BoundBox.intersect(sb.BoundBox):
                continue
            volume, error = cc._kernel(lambda: sa.common(sb).Volume)
            allow = spec.get("interference_allow", {})
            allowed = limit_v + max(allow.get(f"{a}+{b}", 0.0), allow.get(f"{b}+{a}", 0.0),
                                    allow.get(f"{_kind(a)}+{_kind(b)}", 0.0), allow.get(f"{_kind(b)}+{_kind(a)}", 0.0))
            if error or volume > allowed:
                clashes[f"{a}+{b}"] = error or round(volume, 4)
        ctx.check("no_interference", not clashes and len(found) == len(parts), measured=clashes,
                  weight=spec.get("interference_weight", 1.0),
                  expected={"max_mm3": limit_v, "parts": len(parts)},
                  message="no two parts overlap" if not clashes and len(found) == len(parts)
                  else f"overlaps: {clashes}" if clashes else "not every part is present")


def tooth_span(shape, axis, point):
    """(low, high): the extent along ``axis`` of a toothed pulley's outer teeth, from their flanks.

    A tooth flank is a face parallel to the pulley's axis that is not a surface of revolution about it: a plane
    whose normal is square to the axis, or a cylinder whose own axis is parallel to the pulley's but off it. Of
    those, only flanks reaching at least 85 % of the largest flank radius count, which leaves out the teeth of a
    toothed bore. Flanges, hubs and chamfers are planes square to the axis or surfaces of revolution, so they
    never count."""
    import numpy
    a = numpy.asarray(axis, float)
    a = a / numpy.linalg.norm(a)
    p0 = numpy.asarray(point, float)

    def radial(xyz):
        d = numpy.asarray(xyz, float) - p0
        h = d @ a
        return numpy.sqrt(numpy.maximum((d * d).sum(axis=-1) - h * h, 0.0)), h

    flanks = []
    for face in shape.Faces:
        surface = face.Surface
        kind = surface.TypeId
        if kind == "Part::GeomPlane":
            n = numpy.array([surface.Axis.x, surface.Axis.y, surface.Axis.z])
            if abs(n @ a) > 1e-3:
                continue
        elif kind == "Part::GeomCylinder":
            n = numpy.array([surface.Axis.x, surface.Axis.y, surface.Axis.z])
            if numpy.linalg.norm(numpy.cross(n, a)) > 1e-3:
                continue
            centre = surface.Center
            if radial([centre.x, centre.y, centre.z])[0] < 0.3:
                continue        # coaxial: a bore, a hub or a tip circle
        else:
            continue
        xyz = numpy.array([[v.X, v.Y, v.Z] for v in face.Vertexes], float)
        if not len(xyz):
            continue
        r, h = radial(xyz)
        flanks.append((float(r.max()), float(h.min()), float(h.max())))
    if not flanks:
        return None
    top = max(f[0] for f in flanks)
    outer = [f for f in flanks if f[0] >= 0.85 * top]
    return min(f[1] for f in outer), max(f[2] for f in outer)


def extent(shape, axis, point):
    """(low, high): the extent of a solid's vertices along ``axis``, measured from ``point``."""
    import numpy
    a = numpy.asarray(axis, float)
    h = (points(shape) - numpy.asarray(point, float)) @ (a / numpy.linalg.norm(a))
    return float(h.min()), float(h.max())


def own_axis(shape):
    """(axis, point): the axis of a solid of revolution as placed: its principal axis of inertia whose moment
    differs most from the other two, through the coaxial cylinder face that passes closest to its centre of mass
    (the centre itself when no cylinder face is within 0.5 mm)."""
    import numpy
    props = shape.PrincipalProperties
    moments = props["Moments"]
    axes = [props["FirstAxisOfInertia"], props["SecondAxisOfInertia"], props["ThirdAxisOfInertia"]]
    gaps = [min(abs(moments[i] - moments[j]) for j in range(3) if j != i) for i in range(3)]
    a = axes[max(range(3), key=lambda i: gaps[i])]
    a = numpy.array([a.x, a.y, a.z], float)
    a = a / numpy.linalg.norm(a)
    c = shape.CenterOfMass
    c = numpy.array([c.x, c.y, c.z], float)
    best = None
    for face in shape.Faces:
        surface = face.Surface
        if surface.TypeId != "Part::GeomCylinder":
            continue
        n = numpy.array([surface.Axis.x, surface.Axis.y, surface.Axis.z], float)
        if numpy.linalg.norm(numpy.cross(n, a)) > 1e-3:
            continue
        d = c - numpy.array([surface.Center.x, surface.Center.y, surface.Center.z], float)
        off = float(numpy.linalg.norm(d - (d @ a) * a))
        if best is None or off < best[0]:
            best = (off, c - (d - (d @ a) * a))
    point = best[1] if best is not None and best[0] <= 0.5 else c
    return a.tolist(), point.tolist()


def _rides(ctx, spec, placed):
    """One check per belt: on the teeth of every pulley it wraps, as placed (wherever the pulleys were put).
    Returns {ride name: passed}."""
    limit = spec["limit_mm"]
    results = {}
    for ride in spec["rides"]:
        names = [ride["belt"], *ride["pulleys"]]
        out = [n for n in names if placed.get(n) is None]
        measured, ok, why = {}, not out, []
        if not out:
            belt = placed[ride["belt"]]
            for pulley in ride["pulleys"]:
                shape = placed[pulley]
                axis, point = own_axis(shape)
                span = tooth_span(shape, axis, point)
                width = extent(belt, axis, point)
                gap = belt.distToShape(shape)[0]
                measured[pulley] = {"teeth": None if span is None else [round(v, 4) for v in span],
                                    "belt": [round(v, 4) for v in width], "gap_mm": round(gap, 4)}
                if gap > limit:
                    ok = False
                    why.append(f"belt {gap:.3f} mm clear of {pulley}")
                elif span is None or width[0] < span[0] - limit or width[1] > span[1] + limit:
                    ok = False
                    why.append(f"belt off the teeth of {pulley}")
        results[ride["name"]] = ok
        ctx.check(ride["name"], ok, weight=ride["weight"], measured=measured,
                  expected={"belt_within_teeth_of": ride["pulleys"], "tol": limit},
                  message=(f"missing: {', '.join(out)}" if out else
                           "belt on the teeth of " + ", ".join(ride["pulleys"]) + " as placed" if ok else
                           "; ".join(why) + ": " + json.dumps(measured)))
    return results


def _meshes(spec, parts, chosen, placed):
    """Judge every part with ``mesh`` against its mate as placed (see the module notes); returns the pairs judged
    here, which ``no_interference`` leaves out."""
    depth = spec.get("interference_depth_mm", 2 * spec["limit_mm"])
    allow = spec.get("interference_depth_allow", {})
    judged = set()
    for part in parts:
        mate = part.get("mesh")
        name = part.get("name")
        if not mate or placed.get(name) is None or placed.get(mate) is None or not chosen[mate]["ok"]:
            continue
        judged.add(frozenset((name, mate)))
        d, _ = overlap_depth(placed[name], placed[mate])
        design = max(allow.get(f"{name}+{mate}", 0.0), allow.get(f"{mate}+{name}", 0.0),
                     allow.get(f"{_kind(name)}+{_kind(mate)}", 0.0), allow.get(f"{_kind(mate)}+{_kind(name)}", 0.0))
        r = dict(chosen[name])
        r["mesh"] = {"depth_mm": round(d, 4), "allowed_mm": round(design + depth, 4), "ok": d <= design + depth}
        r["ok"] = r["ok"] and r["mesh"]["ok"]
        chosen[name] = r
    return judged


def _teeth(parts, chosen, placed):
    """Judge every part with ``teeth`` against each mate as placed (see the module notes): no overlap as placed, nor
    turned ``play_deg`` each way about its spin axis. Returns the pairs judged, which ``no_interference`` leaves out."""
    import FreeCAD as App
    import cadcheck as cc
    judged = set()
    for part in parts:
        name = part["name"]
        if not part.get("teeth") or placed.get(name) is None or not chosen[name]["ok"]:
            continue
        r = dict(chosen[name])
        r["teeth"] = []
        gear = placed[name]
        axis = App.Vector(*part["spin"]["axis"])
        point = App.Vector(*(part["spin"].get("point") or [0.0, 0.0, 0.0]))
        if part["spin"].get("point") is None:
            point = gear.CenterOfMass
        elif r.get("axial_shift"):
            point = point + App.Vector(*part["play"]["axis"]) * r["axial_shift"]
        for entry in part["teeth"]:
            mate = entry["mate"]
            if placed.get(mate) is None or not chosen[mate]["ok"]:
                continue
            judged.add(frozenset((name, mate)))
            other = placed[mate]
            volumes = {}
            for angle in sorted({0.0, entry["play_deg"], -entry["play_deg"]}):
                shape = gear
                if angle:
                    shape = gear.copy()
                    shape.rotate(point, axis, angle)
                volume, error = (cc._kernel(lambda: shape.common(other).Volume)
                                 if shape.BoundBox.intersect(other.BoundBox) else (0.0, None))
                volumes[f"{angle:+g}"] = round(volume, 4) if not error else error[:80]
            ok = all(isinstance(v, float) and v <= TEETH_OVERLAP_MM3 for v in volumes.values())
            r["teeth"].append({"mate": mate, "play_deg": entry["play_deg"], "overlap_mm3": volumes, "ok": ok})
            r["ok"] = r["ok"] and ok
        chosen[name] = r
    return judged


def overlap_depth(a, b):
    """(depth in mm, volume in mm3) of the overlap of two solids; depth 0 when they do not overlap.

    The depth is the overlap's mean thickness, twice its volume over its surface area. For the thin overlaps
    that matter here (a face pushed into another face, a screw thread modelled at full size in its hole) this
    is how far one part reaches into the other: a slab of thickness t over an area S has volume S t and
    surface 2 S (plus its thin edges), and a thread's shell of thickness t likewise. Unlike the volume, it
    does not grow with the size of the faces in contact, so one rule fits a small screw and a large panel.
    Two solids that coincide exactly, where the boolean finds no overlap, are caught by their centres (see below).
    """
    import cadcheck as cc
    if not a.BoundBox.intersect(b.BoundBox):
        return 0.0, 0.0
    common, error = cc._kernel(lambda: a.common(b))
    if error:
        raise RuntimeError(error)
    volume = common.Volume
    if volume <= 1e-6 or common.Area <= 0:
        # The boolean finds nothing when two solids coincide exactly (two identical balls on one spot). A part whose
        # centre of mass lies inside its own material and inside the other part overlaps it all the same.
        for x, y in ((a, b), (b, a)):
            c = x.CenterOfMass
            if x.isInside(c, 1e-6, True) and y.isInside(c, 1e-6, True):
                return float(min(x.BoundBox.DiagonalLength, y.BoundBox.DiagonalLength)), float(min(x.Volume, y.Volume))
        return 0.0, max(volume, 0.0)
    return 2.0 * volume / common.Area, volume


def _interference_depth(ctx, spec, parts, chosen, placed, meshed=()):
    """No two parts present reach into each other deeper than the design itself does, plus what the placement
    limit allows: a part within ``limit_mm`` of its place can move that far towards a neighbour, and so can the
    neighbour, so ``interference_depth_mm`` is set to twice the limit. Pairs judged by a ``mesh`` part's own check
    are left out. The weight is ``interference_weight`` times the share of placed parts in place."""
    depth = spec["interference_depth_mm"]
    allow = spec.get("interference_depth_allow", {})
    found = [(n, s) for n, s in placed.items() if s is not None]
    clashes, worst = {}, 0.0
    for (a, sa), (b, sb) in itertools.combinations(found, 2):
        if frozenset((a, b)) in meshed:
            continue
        try:
            d, volume = overlap_depth(sa, sb)
        except RuntimeError as exc:
            clashes[f"{a}+{b}"] = str(exc)[:100]
            continue
        if volume <= 1e-6:
            continue
        design = max(allow.get(f"{a}+{b}", 0.0), allow.get(f"{b}+{a}", 0.0),
                     allow.get(f"{_kind(a)}+{_kind(b)}", 0.0), allow.get(f"{_kind(b)}+{_kind(a)}", 0.0))
        worst = max(worst, d - design)
        if d > design + depth:
            clashes[f"{a}+{b}"] = {"depth_mm": round(d, 4), "allowed_mm": round(design + depth, 4),
                                   "volume_mm3": round(volume, 4)}
    movable = [p["name"] for p in parts if not p.get("fixed")]
    in_place = sum(1 for n in movable if chosen[n]["ok"])
    weight = spec.get("interference_weight", 1.0) * in_place / len(movable)
    ctx.check("no_interference", not clashes, weight=weight,
              measured={"clashes": clashes, "worst_depth_beyond_design_mm": round(worst, 4),
                        "solids_checked": len(found), "placed_parts_in_place": in_place},
              expected={"max_depth_beyond_design_mm": depth, "placed_parts": len(movable)},
              message=(f"no two of the {len(found)} solids present overlap deeper than the design allows"
                       f" (weight for {in_place} of {len(movable)} placed parts in place)" if not clashes
                       else f"overlaps: {clashes}"))


def supplied_parts(ctx, spec):
    import Part
    out = {}
    for part in spec["parts"]:
        if part["file"] not in out:
            out[part["file"]] = as_solid(Part.read(str(ctx.input(f"{spec['parts_dir']}/{part['file']}"))))
    return out


def grade(ctx):
    import cadcheck as cc
    spec = load_spec(ctx.reference(SPEC_NAME))
    doc = cc.open_document(ctx.output(spec["output"]))
    grade_shapes(ctx, spec, cc.visible_shapes(doc), supplied_parts(ctx, spec))


def main():
    import cadcheck as cc
    cc.main(grade)
