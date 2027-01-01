"""Read-only evidence evaluation using owner-defined dependency paths."""

from itertools import combinations
from math import isfinite


class InvalidInput(ValueError):
    """The supplied evidence contract is invalid."""


def _check(condition, message):
    if not condition:
        raise InvalidInput(message)


def _object(value, keys):
    _check(type(value) is dict and set(value) == set(keys.split()),
           "invalid object fields")
    return value


def _name(value):
    _check(type(value) is str and 0 < len(value) <= 128
           and value.isascii() and value.isprintable() and value.strip() == value,
           "invalid identifier")
    return value


def _number(value):
    _check(type(value) is int and 0 <= value <= 2**63 - 1,
           "invalid nonnegative integer")
    return value


def _scalar(value):
    if value is None or type(value) is bool:
        return value
    if type(value) is int:
        _check(abs(value) <= 2**63 - 1, "integer out of range")
    elif type(value) is float:
        _check(isfinite(value), "nonfinite number")
    else:
        _check(type(value) is str and len(value) <= 1024
               and not any(0xD800 <= ord(c) <= 0xDFFF for c in value),
               "invalid scalar")
    return value


def _names(values, limit=128):
    _check(type(values) is list and len(values) <= limit, "invalid ID list")
    result = {_name(v) for v in values}
    _check(len(result) == len(values), "duplicate ID")
    return result


def _mapping(value, limit):
    _check(type(value) is dict and 0 < len(value) <= limit, "invalid mapping")
    for key in value:
        _name(key)
    return value


def _paths(graph):
    parents = {n: _names(v) for n, v in _mapping(graph, 128).items()}
    paths = {}
    for group in parents.values():
        _check(group <= parents.keys(), "missing dependency")

    def visit(node, active):
        _check(node not in active, "dependency cycle")
        if node not in paths:
            path = {node}
            for parent in sorted(parents[node]):
                path.update(visit(parent, active | {node}))
            paths[node] = path
        return paths[node]

    for node in sorted(parents):
        visit(node, set())
    return paths


def _contract(m, c):
    _object(m, "tenant work_id domain facts channels dependencies max_age authority")
    _object(c, "as_of unavailable proposal_epoch")
    for key in ("tenant", "work_id", "domain"):
        _name(m[key])
    paths = _paths(m["dependencies"])
    channels = _mapping(m["channels"], 256)
    sources = {_name(v) for v in channels.values()}
    _check(sources <= paths.keys(), "unknown source node")
    _check(type(m["facts"]) is list and 0 < len(m["facts"]) <= 64,
           "invalid facts")
    facts = {}
    for f in m["facts"]:
        _object(f, "id expected sources")
        fid = _name(f["id"])
        allowed = _names(f["sources"])
        _check(fid not in facts and allowed and allowed <= sources,
               "duplicate fact or invalid sources")
        facts[fid] = (_scalar(f["expected"]), allowed)
    _number(m["max_age"])
    auth = _object(m["authority"], "epoch granted")
    _number(auth["epoch"])
    _check(type(auth["granted"]) is bool, "invalid grant")
    _number(c["as_of"])
    _number(c["proposal_epoch"])
    down = _names(c["unavailable"])
    _check(down <= paths.keys(), "unknown unavailable node")
    return paths, channels, facts, down


def _collect(m, observations, c, channels, facts):
    _check(type(observations) is list and len(observations) <= 4096,
           "invalid observations")
    latest, rejected = {}, []
    for index, envelope in enumerate(observations):
        _object(envelope, "channel payload")
        channel = _name(envelope["channel"])
        _check(channel in channels, "unknown channel")
        source = channels[channel]
        p = _object(envelope["payload"],
                    "tenant work_id fact value revision observed_at")
        for key in ("tenant", "work_id", "fact"):
            _name(p[key])
        fid = p["fact"]
        _check(fid in facts, "unknown fact")
        value = _scalar(p["value"])
        rev, at = _number(p["revision"]), _number(p["observed_at"])
        _check(at <= c["as_of"], "future observation")
        if (p["tenant"] != m["tenant"] or p["work_id"] != m["work_id"]
                or source not in facts[fid][1]):
            rejected.append(index)
            continue
        key = (fid, source)
        if key not in latest or rev > latest[key]["revision"]:
            latest[key] = {"revision": rev, "values": {}, "channels": set()}
        row = latest[key]
        if rev == row["revision"]:
            token = (type(value), value)
            values = row["values"]
            values[token] = min(at, values.get(token, at))
            row["channels"].add(channel)
    return latest, rejected


def _evaluate(m, observations, c, method):
    paths, channels, facts, down = _contract(m, c)
    latest, rejected = _collect(m, observations, c, channels, facts)
    reports = []
    for fid, (expected, allowed) in facts.items():
        support, conflicts, unknown, blocked = [], [], [], []
        for source in sorted(allowed):
            path = paths[source]
            if path & down:
                blocked.append({"source": source, "unavailable": sorted(path & down)})
                continue
            row = latest.get((fid, source))
            if row is None:
                unknown.append({"source": source, "reason": "missing"})
                continue
            values = row["values"]
            fresh = [v for v, at in values.items()
                     if c["as_of"] - at <= m["max_age"]]
            if not fresh:
                unknown.append({"source": source, "reason": "stale"})
                continue
            item = {"source": source, "path": sorted(path),
                    "channels": sorted(row["channels"]), "revision": row["revision"],
                    "observed_at": min(values.values())}
            if len(values) > 1 or fresh[0] != (type(expected), expected):
                item["reason"] = "equivocation" if len(values) > 1 else "contradiction"
                conflicts.append(item)
            else:
                support.append(item)
        if method == "naive":
            candidates = [dict(item, channel=alias) for item in support
                          for alias in item["channels"]]
            selected = candidates[:2] if len(candidates) >= 2 else []
        else:
            selected = next(([a, b] for a, b in combinations(support, 2)
                             if paths[a["source"]].isdisjoint(paths[b["source"]])),
                            [])
        ready = bool(selected) and not conflicts
        reports.append({"id": fid, "ready": ready, "selected": selected,
                        "support": support, "conflicts": conflicts,
                        "unknown": unknown, "blocked": blocked})
    evidence = all(f["ready"] for f in reports)
    auth = m["authority"]
    authority = auth["granted"] and auth["epoch"] == c["proposal_epoch"]
    action = evidence and authority and method != "hold_all"
    return {"method": method, "status": "READY" if action else "REVIEW",
            "evidence_ready": evidence, "authority_current": authority,
            "action_ready": action, "facts": reports, "rejected": rejected}


def evaluate(manifest, observations, context):
    """Evaluate independent evidence paths and the advisory authority gate."""
    return _evaluate(manifest, observations, context, "ecology")


def naive(manifest, observations, context):
    """Compare channel labels without checking dependency independence."""
    return _evaluate(manifest, observations, context, "naive")


def hold_all(manifest, observations, context):
    """Retain evidence diagnostics while always withholding action readiness."""
    return _evaluate(manifest, observations, context, "hold_all")
