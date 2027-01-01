"""Deterministic, tenant-scoped evidence impact analysis. Standard library only."""
import argparse
import json
import sys
from collections import defaultdict, deque

SCHEMA = "cfa.impact.input/v1"


def require(condition):
    if not condition:
        raise ValueError("invalid impact input")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError("invalid JSON constant")


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()))


def identifier(value):
    require(type(value) is str and bool(value.strip()))
    return value


def integer(value):
    require(type(value) is int)
    return value


def proof_key(obj):
    return (identifier(obj["tenant"]), identifier(obj["id"]),
            integer(obj["version"]))


def validate(data):
    fields(data, "schema as_of proofs decisions invalidate")
    require(data["schema"] == SCHEMA)
    now = integer(data["as_of"])
    for name in ("proofs", "decisions", "invalidate"):
        require(type(data[name]) is list)
    proofs, fresh, decisions, groups = set(), set(), {}, {}
    reverse_proof, reverse_decision = defaultdict(set), defaultdict(set)
    for p in data["proofs"]:
        fields(p, "tenant id version observed_at max_age valid")
        key = proof_key(p)
        require(key not in proofs and type(p["valid"]) is bool)
        observed, age = integer(p["observed_at"]), integer(p["max_age"])
        require(observed <= now and age >= 0)
        proofs.add(key)
        if p["valid"] and observed + age >= now:
            fresh.add(key)
    for d in data["decisions"]:
        fields(d, "tenant id owner obligation closed alternatives")
        key = (identifier(d["tenant"]), identifier(d["id"]))
        identifier(d["owner"])
        identifier(d["obligation"])
        require(key not in decisions and type(d["closed"]) is bool)
        decisions[key], groups[key] = d, []
        alternatives = d["alternatives"]
        require(type(alternatives) is list and alternatives)
        for group in alternatives:
            require(type(group) is list and group)
            refs = []
            for ref in group:
                require(type(ref) is dict)
                kind = ref.get("kind")
                require(kind in ("proof", "decision"))
                fields(ref, "kind id version" if kind == "proof" else "kind id")
                target = (key[0], identifier(ref["id"]))
                if kind == "proof":
                    target += (integer(ref["version"]),)
                    reverse_proof[target].add(key)
                else:
                    reverse_decision[target].add(key)
                refs.append(target)
            groups[key].append(refs)
    invalid = set()
    for item in data["invalidate"]:
        fields(item, "tenant id version")
        key = proof_key(item)
        require(key in proofs)
        invalid.add(key)
    return fresh, decisions, groups, reverse_proof, reverse_decision, invalid


def supported(groups, fresh):
    known = set(fresh)
    queue = deque(known)
    reverse = defaultdict(list)
    remaining = []
    owners = []

    # Each distinct reference contributes once to its AND group.
    for key, alternatives in groups.items():
        for group in alternatives:
            refs = set(group)
            index = len(remaining)
            remaining.append(len(refs))
            owners.append(key)
            for ref in refs:
                reverse[ref].append(index)
            if not refs and key not in known:
                known.add(key)
                queue.append(key)

    # Completing any alternative supports its decision exactly once.
    while queue:
        ref = queue.popleft()
        for index in reverse.get(ref, ()):
            remaining[index] -= 1
            if remaining[index] == 0:
                key = owners[index]
                if key not in known:
                    known.add(key)
                    queue.append(key)
    return known


def candidates(invalid, reverse_proof, reverse_decision):
    seen = set()
    queue = deque(d for p in sorted(invalid) for d in sorted(reverse_proof[p]))
    while queue:
        key = queue.popleft()
        if key not in seen:
            seen.add(key)
            queue.extend(sorted(reverse_decision[key] - seen))
    return seen


def reference(key):
    if len(key) == 3:
        return {"kind": "proof", "id": key[1], "version": key[2]}
    return {"kind": "decision", "id": key[1]}


def analyze(data):
    fresh, decisions, groups, rp, rd, invalid = validate(data)
    before = supported(groups, fresh)
    after = supported(groups, fresh - invalid)
    impacted = candidates(invalid, rp, rd)
    rows = []
    for key, d in sorted(decisions.items()):
        if not d["closed"]:
            status, reason = "OPEN", "previously_open"
        elif key not in before:
            status, reason = "REVIEW", "unsupported_before"
        elif key not in after:
            status, reason = "REOPEN", "support_lost"
        else:
            status, reason = "KEEP", "support_remains"
        refs = {ref for group in groups[key] for ref in group}
        broken = [reference(ref) for ref in sorted(refs)
                  if ref in before and ref not in after]
        unavailable = [reference(ref) for ref in sorted(refs)
                       if ref not in before]
        rows.append({"tenant": key[0], "id": key[1], "owner": d["owner"],
                     "obligation": d["obligation"], "status": status,
                     "candidate": key in impacted, "reason": reason,
                     "broken": broken, "unavailable_before": unavailable})
    return {"schema": "cfa.impact.report/v1", "decisions": rows}


def demo():
    data = {"schema": SCHEMA, "as_of": 100, "proofs": [], "decisions": [],
            "invalidate": [{"tenant": "T1", "id": "report", "version": 1}]}

    def p(name):
        return {"kind": "proof", "id": name, "version": 1}

    def d(name):
        return {"kind": "decision", "id": name}

    for tenant in ("T1", "T2"):
        for name, observed in (("report", 90), ("independent", 99), ("old", 70)):
            data["proofs"].append({"tenant": tenant, "id": name, "version": 1,
                                   "observed_at": observed, "max_age": 10,
                                   "valid": True})
        specs = [
            ("D1", "Disable account", [[p("report")]]),
            ("D2", "Revoke access", [[p("report")], [p("independent")]]),
            ("D3", "Close account ticket", [[d("D1")]]),
            ("D4", "Close access ticket", [[d("D2")]]),
            ("D5", "Verify equipment", [[p("missing")]]),
            ("D6", "Confirm exit", [[d("D7")]]),
            ("D7", "Approve exit", [[d("D6")]]),
            ("D8", "Verify badge", [[p("old")]]),
            ("D9", "Notify manager", [[p("report")]]),
        ]
        for name, obligation, alternatives in specs:
            data["decisions"].append(
                {"tenant": tenant, "id": name, "owner": "offboarding",
                 "obligation": obligation, "closed": name != "D9",
                 "alternatives": alternatives})
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--export", action="store_true")
    mode.add_argument("--analyze", metavar="PATH")
    args = parser.parse_args()
    try:
        if args.analyze is None:
            data = demo()
        else:
            if args.analyze == "-":
                raw = sys.stdin.buffer.read()
            else:
                with open(args.analyze, "rb") as source:
                    raw = source.read()
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                              parse_constant=reject_constant)
        result = data if args.export else analyze(data)
        output = json.dumps(result, ensure_ascii=True, sort_keys=True,
                            indent=2, allow_nan=False)
    except (ValueError, OSError, RecursionError):
        print("Invalid input or unreadable file.", file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
