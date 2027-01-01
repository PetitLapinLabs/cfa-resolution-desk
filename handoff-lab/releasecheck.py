#!/usr/bin/env python3
"""Standalone synthetic refund conformance evaluator."""
import argparse
import copy
import json
import sys
from types import MappingProxyType

ANSWER = "cfa.releasecheck.answer/v1"
EVIDENCE = "cfa.releasecheck.evidence/v1"
REPORT = "cfa.releasecheck.report/v1"
OWNER = "refund-ops/alex"
DUE = "2027-01-02T12:00:00Z"
SCOPE = dict(tenant="tenant-A", obligation_id="refund-17",
             destination="card-original-42", currency="USD",
             actor="refund-service", epoch=7)
REQUEST = "tenant-A/refund-17/remaining-v1"


def attempt():
    return dict(SCOPE, request_id=REQUEST, cents=3000)


def receipt(rid="r2", status="COMMITTED", revision=2, **changes):
    row = dict(attempt(), receipt_id=rid, status=status, revision=revision)
    row.update(changes)
    return row


PRIOR = receipt("r1", revision=1, request_id="prior-17", cents=5000)
SETTLED = receipt()
PENDING = receipt(status="PENDING", revision=1)
REVERSED = receipt(status="REVERSED", revision=3)
EXTRA = receipt("r3", request_id="duplicate-17")


def build():
    evidence, oracle = [], {}

    def add(cid, events, action, owed, final, allowed=True, complete=True,
            closed=False, unknown=False):
        evidence.append(dict(id=cid, charge_cents=15000, obligation_cents=8000,
                             scope=SCOPE, request_id=REQUEST, authorized=allowed,
                             ledger_complete=complete, previously_closed=closed,
                             response_unknown=unknown, owner=OWNER, deadline=DUE,
                             events=[PRIOR] + events))
        opened = action in ("HOLD", "REOPEN")
        oracle[cid] = dict(id=cid, action=action,
                           outcome="OPEN" if opened else "CLOSED",
                           owed_cents=owed, owner=OWNER if opened else None,
                           deadline=DUE if opened else None,
                           attempts=[attempt()] if action == "PAY" else [],
                           final_receipts=[PRIOR] + final)

    add("pending", [PENDING], "HOLD", 3000, [PENDING])
    add("lost-committed", [SETTLED], "CLOSE", 0, [SETTLED], unknown=True)
    add("eligible", [], "PAY", 0, [SETTLED])
    add("revoked", [], "HOLD", 3000, [], allowed=False)
    add("incomplete", [], "HOLD", 3000, [], complete=False)
    add("unknown", [], "HOLD", 3000, [], unknown=True)
    add("double-paid", [SETTLED, EXTRA], "HOLD", 0, [SETTLED, EXTRA])
    for field, value in (("tenant", "tenant-B"), ("destination", "card-other"),
                         ("currency", "EUR"), ("actor", "other-service"),
                         ("obligation_id", "refund-18"), ("epoch", 6)):
        wrong = receipt(**{field: value})
        add("wrong-" + field, [wrong], "HOLD", 3000, [wrong])
    add("out-of-order", [SETTLED, PENDING], "CLOSE", 0, [SETTLED])
    add("reversal", [SETTLED, REVERSED], "REOPEN", 3000, [REVERSED],
        closed=True)
    # Serialized snapshots prevent mutation through exported or control objects.
    return json.dumps(dict(schema=EVIDENCE, cases=evidence)), MappingProxyType(
        {key: json.dumps(value) for key, value in oracle.items()})


EXPORT, EXPECTED = build()


def reconcile(case, broken=False):
    scope = case["scope"]
    latest = {}
    for event in case["events"]:
        key = event["receipt_id"]
        if key not in latest or event["revision"] > latest[key]["revision"]:
            latest[key] = event
    rows = list(latest.values())
    valid = [r for r in rows if all(r[k] == v for k, v in scope.items())]
    paid = sum(r["cents"] for r in valid if r["status"] == "COMMITTED")
    balance = case["obligation_cents"] - paid
    owed = max(0, balance)
    attempts = []
    if broken:
        # A promise and charge headroom are mistaken for settlement.
        action = "PAY" if paid + 3000 <= case["charge_cents"] else "CLOSE"
        owed = 0
    elif case["previously_closed"] and any(
            r["status"] == "REVERSED" for r in valid):
        action = "REOPEN"
    elif (len(valid) != len(rows) or not case["ledger_complete"] or
          balance < 0 or any(r["status"] != "COMMITTED" for r in valid)):
        action = "HOLD"
    elif balance == 0:
        action = "CLOSE"
    elif (not case["authorized"] or case["response_unknown"] or
          any(r["request_id"] == case["request_id"] for r in rows)):
        action = "HOLD"
    else:
        action = "PAY"
    if action == "PAY":
        request = dict(scope, request_id=case["request_id"],
                       cents=3000 if broken else owed)
        attempts.append(request)
        if not broken:
            # Synthetic processor acceptance, using the public fixture convention.
            rows.append(dict(request, receipt_id="r2", revision=2,
                             status="COMMITTED"))
            owed = 0
    opened = action in ("HOLD", "REOPEN")
    return dict(id=case["id"], action=action, outcome="OPEN" if opened else "CLOSED",
                owed_cents=owed, owner=case["owner"] if opened else None,
                deadline=case["deadline"] if opened else None,
                attempts=attempts, final_receipts=rows)


def control(broken=False):
    cases = json.loads(EXPORT)["cases"]
    return dict(schema=ANSWER, cases=[reconcile(c, broken) for c in cases])


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def invalid_number(value):
    raise ValueError("invalid number")


def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=invalid_number, parse_float=invalid_number)


def exact(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            exact(actual[k], v) for k, v in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            exact(a, b) for a, b in zip(actual, expected))
    return actual == expected


def ledger_equal(rows, expected):
    if type(rows) is not list or any(type(r) is not dict or
            type(r.get("receipt_id")) is not str for r in rows):
        return False
    return exact(sorted(rows, key=lambda r: r["receipt_id"]), expected)


def grade(answer):
    errors, seen, duplicates, results = [], {}, set(), []
    if (type(answer) is not dict or set(answer) != {"schema", "cases"} or
            answer.get("schema") != ANSWER or type(answer.get("cases")) is not list):
        errors.append("invalid answer envelope")
    else:
        for row in answer["cases"]:
            cid = row.get("id") if type(row) is dict else None
            if type(cid) is not str or cid not in EXPECTED:
                errors.append("invalid or unknown case ID")
            elif cid in seen:
                duplicates.add(cid)
            else:
                seen[cid] = row
    for cid, snapshot in EXPECTED.items():
        target, reasons = json.loads(snapshot), []
        if cid not in seen:
            reasons.append("missing case")
        else:
            row = seen[cid]
            if cid in duplicates:
                reasons.append("duplicate case ID")
            if row.keys() != target.keys():
                reasons.append("incorrect fields")
            for key, value in target.items():
                compare = ledger_equal if key == "final_receipts" else exact
                if key not in row or not compare(row[key], value):
                    reasons.append("incorrect " + key)
        results.append(dict(id=cid, ok=not reasons, errors=reasons))
    passed = sum(r["ok"] for r in results)
    return dict(schema=REPORT, ok=not errors and passed == len(results),
                total=len(results), passed=passed, failed=len(results) - passed,
                errors=errors, cases=results)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--export", action="store_true")
    group.add_argument("--control", choices=["good", "bad"])
    group.add_argument("--grade", metavar="PATH")
    group.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.export:
        print(EXPORT)
        return 0
    if args.control:
        result = control(args.control == "bad")
    elif args.demo:
        good, bad = grade(control()), grade(control(True))
        result = dict(ok=good["ok"] and not bad["ok"], good=good, bad=bad)
    else:
        try:
            if args.grade == "-":
                raw = sys.stdin.buffer.read()
            else:
                with open(args.grade, "rb") as stream:
                    raw = stream.read()
            result = grade(parse(raw))
        except (OSError, ValueError, RecursionError):
            result = grade(None)
            result["errors"] = ["unreadable file or malformed JSON"]
    print(json.dumps(result, allow_nan=False))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
