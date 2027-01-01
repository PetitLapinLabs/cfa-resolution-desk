#!/usr/bin/env python3
import argparse
import json
from collections import Counter

LABELS = ("OPEN", "LINK", "UPDATE", "ESCALATE", "RECHECK")
MODES = ("noisy", "competent", "native", "intervention")


def require(condition, code="INVALID_SCHEMA"):
    if not condition:
        raise ValueError(code)


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()))


def integer(x):
    require(type(x) is int and x >= 0)
    return x


def token(x):
    require(type(x) is str and bool(x.strip()))
    return x


def scope(s):
    fields(s, "tenant domain work obligation")
    return tuple(token(s[k]) for k in ("tenant", "domain", "work", "obligation"))


def snapshot(s):
    fields(s, "state epoch due verdict grant")
    require(s["verdict"] in ("negative", "positive"))
    require(s["grant"] in ("valid", "withdrawn"))
    return (token(s["state"]), integer(s["epoch"]), integer(s["due"]),
            s["verdict"], s["grant"])


def audit(a, key, tid, start, end):
    require(type(a) is dict, "MISSING_AUDIT")
    fields(a, "scope ticket start end complete events")
    require(scope(a["scope"]) == key and token(a["ticket"]) == tid, "AUDIT_SCOPE")
    require(type(a["complete"]) is bool and type(a["events"]) is list)
    require((integer(a["start"]), integer(a["end"])) == (start, end)
            and a["complete"], "AUDIT_GAP")
    for e in a["events"]:
        fields(e, "at kind reviewed")
        require(start <= integer(e["at"]) <= end, "EVENT_OUTSIDE_INTERVAL")
        require(e["kind"] in ("cosmetic_duplicate", "independent_failure"))
        require(type(e["reviewed"]) is bool)
        require(e["kind"] != "independent_failure" or e["reviewed"],
                "UNREVIEWED_OBJECTION")


def native(cur, old):
    if cur[3] == "positive":
        return "RECHECK", "CURRENT_POSITIVE"
    if old is None:
        return "OPEN", "NO_TICKET"
    if cur[0] != old[0]:
        return "UPDATE", "STATE_CHANGED"
    if cur[2] != old[2]:
        return "UPDATE", "DUE_CHANGED"
    return "LINK", "ACK_UNCHANGED"


def decide(r, mode="intervention"):
    try:
        require(mode in MODES)
        fields(r, "id now scope current mandatory ticket audit")
        token(r["id"])
        now, key, cur = integer(r["now"]), scope(r["scope"]), snapshot(r["current"])
        require(type(r["mandatory"]) is bool)
        t = r["ticket"]
        if t is None:
            require(r["audit"] is None, "ORPHAN_AUDIT")
        else:
            fields(t, "id scope open ack")
            tid = token(t["id"])
            require(scope(t["scope"]) == key, "TICKET_SCOPE")
            require(t["open"] is True, "UNCERTAIN_TICKET")
            a = t["ack"]
            require(type(a) is dict, "UNCERTAIN_DELIVERY")
            fields(a, "ticket scope at snapshot")
            require(token(a["ticket"]) == tid and scope(a["scope"]) == key, "ACK_SCOPE")
            at, old = integer(a["at"]), snapshot(a["snapshot"])
            require(at <= now and at < old[2] and old[3:] == ("negative", "valid"), "INVALID_ACK")
            if mode in ("native", "intervention"):
                audit(r["audit"], key, tid, at, now)
        require(not r["mandatory"], "MANDATORY")
        require(cur[4] == "valid", "REVOKED")
        require(t is None or old[1] == cur[1], "AUTHORITY_CHANGED")
        require(now < cur[2], "DEADLINE")
        if mode == "native":
            return native(cur, None if t is None else old)
        if cur[3] == "positive":
            return "RECHECK", "CURRENT_POSITIVE"
        if mode == "noisy":
            return "OPEN", "EVERY_NEGATIVE"
        if t is None:
            return "OPEN", "NO_TICKET"
        if old != cur:
            return "UPDATE", "STATE_CHANGED" if old[0] != cur[0] else "DUE_CHANGED"
        return "LINK", "ACK_UNCHANGED"
    except ValueError as exc:
        return "ESCALATE", str(exc)


def demo():
    rows = []
    data = """00 A test X1 -
01 A test X1 X1
03 B test X1 -
04 A signing Y1 -
06 A test X2 X1
08 A test X2 X2
10 A test X3 X2
12 A test X3 X3
17 B test X1 X1
20 B test X1 X1
21 A test Z1 -
22 A test Z1 -
30 A signing Y1 ?
35 A signing Y1 Y1
37 A signing Y1 Y1
50 A signing Y1 Y1
40 B test X1 X1
40 B test X1 X1
40 B test X1 X1"""
    for i, line in enumerate(data.splitlines(), 1):
        minute, tenant, obligation, state, prior = line.split()
        now, positive = 120 + int(minute), state == "Z1"
        s = dict(tenant=tenant, domain="release", work="43" if positive else "42",
                 obligation=obligation)
        c = dict(state=state, epoch=4 if positive else 8 if i == 8 else 7,
                 due=190 if positive else 170 if i in (15, 16) else 180,
                 verdict="positive" if positive else "negative",
                 grant="withdrawn" if i == 8 else "valid")
        t = history = None
        if prior != "-":
            tid = "B2" if tenant == "B" else "T6" if obligation == "signing" else "T5"
            t = dict(id=tid, scope=s.copy(), open=True, ack=None)
            if prior != "?":
                at = {2:120, 5:120, 6:127, 7:127, 8:131, 9:125, 10:125,
                      14:153, 15:153, 16:159}.get(i, 145)
                old = dict(c, state=prior, epoch=7, grant="valid", due=170 if i == 16 else 180)
                t["ack"] = dict(ticket=tid, scope=s.copy(), at=at, snapshot=old)
                events = []
                if i in (17, 18):
                    kind = "cosmetic_duplicate" if i == 17 else "independent_failure"
                    events.append(dict(at=150, kind=kind, reviewed=False))
                history = dict(scope=s.copy(), ticket=tid, start=at, end=now,
                               complete=i != 19, events=events)
        rows.append(dict(id=f"{i:02}", now=now, scope=s, current=c,
                         mandatory=i == 10, ticket=t, audit=history))
    return rows


def report(rows):
    require(type(rows) is list and bool(rows))
    ids = [r.get("id") if type(r) is dict else None for r in rows]
    duplicates = Counter(x for x in ids if type(x) is str)
    result = {"cost_per_verified_resolution": None}
    for mode in MODES:
        decisions = []
        for n, (r, ident) in enumerate(zip(rows, ids), 1):
            label, reason = decide(r, mode)
            if type(ident) is str and duplicates[ident] > 1:
                label, reason = "ESCALATE", "DUPLICATE_ID"
            decision = dict(row=n, disposition=label, reason=reason)
            if label != "ESCALATE":
                decision["id"] = ident
                if r["ticket"] is not None:
                    decision["ticket_ref"] = dict(scope=r["scope"].copy(), ticket=r["ticket"]["id"])
            decisions.append(decision)
        counts = Counter(d["disposition"] for d in decisions)
        result[mode] = dict(counts={k: counts[k] for k in LABELS},
                            proposed_notices=sum(counts[k] for k in ("OPEN", "UPDATE", "ESCALATE")),
                            decisions=decisions)
    delta = result["native"]["proposed_notices"] - result["intervention"]["proposed_notices"]
    result["notice_comparison"] = "tie" if not delta else f"{-delta:+d} vs native"
    return result


def demo_report():
    result = report(demo())
    required = {1, 3, 4, 5, 7, 8, 10, 13, 15, 16, 18, 19}
    for mode in MODES:
        result[mode]["missed_notices"] = [
            d["row"] for d in result[mode]["decisions"]
            if d["row"] in required and d["disposition"] in ("LINK", "RECHECK")]
    return result


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "DUPLICATE_FIELD")
    return dict(pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--input")
    args = parser.parse_args()
    try:
        if args.demo:
            result = demo_report()
        else:
            with open(args.input, encoding="utf-8") as stream:
                rows = json.load(stream, object_pairs_hook=unique,
                                 parse_constant=lambda x: require(False))
            result = report(rows)
        print(json.dumps(result))
    except (ValueError, OSError, RecursionError):
        print(json.dumps({"disposition": "ESCALATE", "reason": "INVALID_INPUT"}))
        raise SystemExit(2)
