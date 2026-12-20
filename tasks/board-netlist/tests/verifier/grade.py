"""board-netlist: grade /workspace/netlist.json against the pin groups the board's views show.

reference.json (made by source/prepare.py from the layout) holds the net of every pin that can be identified in the
views and the graded groups: identifiable pins joined by copper the views show (source/prepare.py proves both on
the rendered images). Connections made only through hidden copper are never required.

Blocks. Every graded pin belongs to a functional block of the design (reference.json "blocks", "pin_blocks"): the
signal connections of each schematic sheet, and each ground or supply net once per sheet whose parts it joins.

Checks. A group's pins in each of its blocks are split into checks of at most CHUNK + 1 pins (n pins give
ceil((n - 1) / CHUNK) checks, shared out evenly). For a group, its submitted net is the submitted net holding most
of its pins. A check passes when all its pins are in that net. Each identifiable pin of another board net found in
that net (a pin wrongly joined, whether or not the copper between them is visible) fails one more check, once per
board net: a stray pin in the submitted net of several groups of one board net (the chunks of a large group, or
groups of one rail joined only through hidden copper) is charged to one check of those groups, not to each group.

Score. A block is complete when all its checks pass. The score is the weighted share of complete blocks (each block
weighs the square root of its graded pin count, none more than a fifth of the total). grade.json keeps every check
(with no weight of its own), one "block:<name>" check per block carrying the block's weight, and two secondary
figures of no weight: groups_right (share of graded groups whose checks all pass) and pins_right (share of graded
pins that sit in their group's submitted net).

Submitted nets that share a pin are one net. Net names, the order of nets and pins, and how a net is split into
fragments (as long as no fragment mixes nets) do not matter beyond the rule above; a two-pin resistor, capacitor,
inductor or ferrite bead may be numbered either way round; and the footprint's own names for small pads merged into
a larger pad (reference.json "aliases") name that pad's pin. Pins that cannot be identified in the views are not in
reference.json and are ignored wherever they are listed. The score is the passed weight over the total (the block
weights); the run passes only when every check passes. Plain Python: the verifier needs no CAD tools.
"""

import json
import math
import os
from pathlib import Path
import sys
import traceback

TESTS = Path(os.environ.get("CAD_TESTS", "/tests"))
WORK = Path(os.environ.get("CAD_WORKSPACE", "/workspace"))
OUT = Path(os.environ.get("CAD_GRADE_PATH", "/tmp/cad-grade.json"))
CHUNK = 4


def chunks(pins):
    """Split a group's pins into ceil((n - 1) / CHUNK) nearly equal parts, in order."""
    k = max(1, math.ceil((len(pins) - 1) / CHUNK))
    size, extra = divmod(len(pins), k)
    out, i = [], 0
    for j in range(k):
        n = size + (1 if j < extra else 0)
        out.append(pins[i:i + n])
        i += n
    return out


def read_submission(path, aliases):
    data = json.loads(path.read_text(encoding="utf-8"))
    nets = data.get("nets") if isinstance(data, dict) else None
    if not isinstance(nets, list):
        raise ValueError("netlist.json must be an object with a list `nets`")
    out = []
    for k, net in enumerate(nets):
        terms = net.get("terminals") if isinstance(net, dict) else None
        if not isinstance(terms, list):
            raise ValueError(f"net {k} has no list `terminals`")
        pins = []
        for t in terms:
            if not (isinstance(t, (list, tuple)) and len(t) == 2):
                raise ValueError(f"net {k}: a terminal must be [designator, pin]")
            ref, num = str(t[0]).strip(), str(t[1]).strip()
            pins.append((ref, aliases.get(ref, {}).get(num, num)))
        out.append(pins)
    return out


def merged(nets):
    """Union nets that share a pin; return pin -> net id."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for pins in nets:
        for p in pins:
            find(p)
        for p in pins[1:]:
            parent[find(p)] = find(pins[0])
    return {p: find(p) for p in parent}


def flip(member, part):
    a, b = (part, "1"), (part, "2")
    ma, mb = member.pop(a, None), member.pop(b, None)
    if mb is not None:
        member[a] = mb
    if ma is not None:
        member[b] = ma


def settle_free_clusters(parts, member, pin_net, known):
    """Two-pin parts that nothing settled (their submitted nets hold no settled pin) are numbered as a cluster: parts
    whose pins share submitted nets are tried together under every combination of numberings (greedy single flips
    for very large clusters), keeping the one under which the submitted nets they touch hold the most pairs of pins
    of one board net and the fewest pairs of pins of different board nets. Flipping only renames a part's two pins,
    so no numbering can make a netlist with a wrong connection right."""
    parts = sorted(parts)
    net_parts = {}
    for r in parts:
        for n in ("1", "2"):
            if (r, n) in member:
                net_parts.setdefault(member[(r, n)], set()).add(r)
    parent = {r: r for r in parts}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for rs in net_parts.values():
        rs = sorted(rs)
        for r in rs[1:]:
            parent[find(r)] = find(rs[0])
    clusters = {}
    for r in parts:
        clusters.setdefault(find(r), []).append(r)

    def score(cluster):
        nets = {member[(r, n)] for r in cluster for n in ("1", "2") if (r, n) in member}
        content = {}
        for pin, net_id in member.items():
            if net_id in nets and pin in known:
                content.setdefault(net_id, []).append(pin_net[pin[0]][pin[1]])
        total = 0
        for names in content.values():
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    total += 1 if names[i] == names[j] else -1
        return total

    for cluster in clusters.values():
        if len(cluster) <= 12:
            best, best_mask = score(cluster), 0
            for mask in range(1, 1 << len(cluster)):
                for k, r in enumerate(cluster):
                    if mask >> k & 1:
                        flip(member, r)
                val = score(cluster)
                if val > best:
                    best, best_mask = val, mask
                for k, r in enumerate(cluster):
                    if mask >> k & 1:
                        flip(member, r)
            for k, r in enumerate(cluster):
                if best_mask >> k & 1:
                    flip(member, r)
        else:
            improved = True
            while improved:
                improved = False
                for r in cluster:
                    before = score(cluster)
                    flip(member, r)
                    if score(cluster) > before:
                        improved = True
                    else:
                        flip(member, r)


def grade():
    ref = json.loads((TESTS / "verifier" / "reference.json").read_text())
    groups, pin_net = ref["groups"], ref["pin_net"]
    try:
        member = merged(read_submission(WORK / "netlist.json", ref.get("aliases", {})))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"pass": False, "score": 0.0, "infra_error": None,
                "checks": {"candidate": {"pass": False, "required": True, "weight": 0.0, "message": str(exc)[:300]}}}
    known = {(r, n) for r, nums in pin_net.items() for n in nums}
    # Two-pin non-polar parts may be numbered either way. Each such part takes the numbering under which its pins
    # share submitted nets with more settled pins of their own board nets and fewer of other nets. Pins of other
    # parts are settled from the start; a part's pins become settled once its numbering is decided, so decisions
    # spread from the chips outwards; parts that nothing decides are numbered together as clusters (below).
    either = set(ref["two_pin_either_way"])
    settled = {p for p in known if p[0] not in either}

    def agreement(part, mapping, content):
        total = 0
        for true_pin, sub_pin in mapping.items():
            net_id = member.get(sub_pin)
            if net_id is None or true_pin[1] not in pin_net.get(part, {}):
                continue
            own_net = pin_net[part][true_pin[1]]
            for q in content.get(net_id, []):
                total += 1 if pin_net[q[0]][q[1]] == own_net else -1
        return total

    undecided = sorted(either)
    while undecided:
        content = {}
        for pin, net_id in member.items():
            if pin in settled:
                content.setdefault(net_id, []).append(pin)
        left = []
        for part in undecided:
            a, b = (part, "1"), (part, "2")
            swapped, same = agreement(part, {a: b, b: a}, content), agreement(part, {a: a, b: b}, content)
            if swapped > same:
                flip(member, part)
            if swapped == same:
                left.append(part)
            else:
                settled |= {a, b} & known
        if len(left) == len(undecided):
            break
        undecided = left
    settle_free_clusters(undecided, member, pin_net, known)
    member = {p: i for p, i in member.items() if p in known}       # pins that cannot be identified are ignored
    content = {}
    for pin, net in member.items():
        content.setdefault(net, set()).add(pin)

    graded = []
    for g in groups:
        pins = [tuple(p) for p in g["pins"]]
        ids = [member.get(p) for p in pins if member.get(p) is not None]
        own = max(set(ids), key=lambda i: (ids.count(i), -min(pins.index(p) for p in pins if member.get(p) == i))) \
            if ids else None
        foreign = sorted(p for p in content.get(own, ()) if pin_net[p[0]][p[1]] != g["net"]) if own else []
        parts, blocks = [], []                  # the group's pins of each block, chunked on their own
        for b in dict.fromkeys(g["pin_blocks"]):
            for part in chunks([p for p, pb in zip(pins, g["pin_blocks"]) if pb == b]):
                parts.append(part)
                blocks.append(b)
        results = [own is not None and all(member.get(p) == own for p in part) for part in parts]
        graded.append((g, pins, own, foreign, parts, results, blocks))
    # Each wrongly joined pin is charged once per board net: it fails the first still-passing check among the groups
    # of that net whose submitted net holds it (none more if all those checks already fail).
    by_net = {}
    for k, item in enumerate(graded):
        by_net.setdefault(item[0]["net"], []).append(k)
    for ks in by_net.values():
        for stray in sorted({p for k in ks for p in graded[k][3]}):
            slot = next(((k, j) for k in ks if stray in graded[k][3]
                         for j, ok in enumerate(graded[k][5]) if ok), None)
            if slot:
                graded[slot[0]][5][slot[1]] = False

    checks, block_ok = {}, {b: True for b in ref["blocks"]}
    groups_ok, pins_ok, pins_all = 0, 0, 0
    for g, pins, own, foreign, parts, results, blocks in graded:
        foreign = [list(p) for p in foreign]
        groups_ok += all(results)
        pins_all += len(pins)
        pins_ok += sum(1 for p in pins if own is not None and member.get(p) == own)
        for j, (part, ok, b) in enumerate(zip(parts, results, blocks)):
            block_ok[b] &= ok
            name = f"{g['net'] or 'net'}:{pins[0][0]}.{pins[0][1]}" + (f"#{j + 1}" if len(parts) > 1 else "")
            missing = [list(p) for p in part if member.get(p) is None]
            apart = [list(p) for p in part if member.get(p) is not None and member.get(p) != own]
            msg = "pins in the group's net" if ok else "; ".join(x for x in (
                f"missing {missing[:6]}" if missing else "",
                f"in another net than the group's {apart[:6]}" if apart else "",
                f"group's net holds pins of other nets {foreign[:6]}" if foreign and not missing and not apart else "")
                if x)
            checks[name] = {"pass": ok, "required": False, "weight": 0.0, "block": b,
                            "measured": {"missing": missing, "apart": apart, "foreign": foreign[:10]},
                            "expected": {"pins": [list(p) for p in part], "group_size": len(pins)},
                            "message": msg[:500], "detail": None}
    # The score: the weighted share of blocks whose every check passes. Chunk checks above carry no weight of their
    # own; the two secondary figures below carry none either.
    for b, info in ref["blocks"].items():
        failed = sorted(n for n, c in checks.items() if c.get("block") == b and not c["pass"])
        checks[f"block:{b}"] = {"pass": block_ok[b], "required": False, "weight": info["weight"],
                                "measured": {"failed_checks": failed[:20]},
                                "expected": {"graded_pins": info["graded_pins"]},
                                "message": "block complete" if block_ok[b] else f"{len(failed)} checks fail",
                                "detail": None}
    for key, num, den, what in (("groups_right", groups_ok, len(graded), "graded groups completely right"),
                                ("pins_right", pins_ok, pins_all, "graded pins in their group's net")):
        checks[key] = {"pass": num == den, "required": False, "weight": 0.0, "measured": round(num / den, 6),
                       "expected": 1.0, "message": f"{num} of {den} {what}", "detail": None}
    total = sum(c["weight"] for c in checks.values())
    score = sum(c["weight"] for c in checks.values() if c["pass"]) / total
    passed = all(c["pass"] for c in checks.values())
    return {"pass": passed, "score": 1.0 if passed else round(score, 6), "checks": checks, "infra_error": None}

if __name__ == "__main__":
    try:
        result = grade()
    except Exception:
        result = {"pass": False, "score": 0.0, "checks": {}, "infra_error": traceback.format_exc()[-3000:]}
    OUT.write_text(json.dumps(result) + "\n")
    print("GRADE", json.dumps({k: result[k] for k in ("pass", "score")}))
    sys.exit(0)
