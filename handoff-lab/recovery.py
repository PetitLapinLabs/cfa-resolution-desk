"""Deterministic, read-only reconciliation of synthetic recovery evidence."""
import argparse
import json
import sys
import time

INPUT = "cfa.recovery.input/v1"
REPORT = "cfa.recovery.report/v1"
LIMIT = 4_000_000
MONEY = 10**12
CLOCK = 253402300799


def require(ok):
    if not ok:
        raise ValueError("invalid recovery input")


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()))


def number(n, upper=CLOCK):
    require(type(n) is int and 0 <= n <= upper)
    return n


def strings(obj, names):
    for key in names.split():
        v = obj[key]
        require(type(v) is str and 0 < len(v) <= 128 and v == v.strip()
                and v.isprintable())


def array(items, minimum=0, maximum=10000):
    require(type(items) is list and minimum <= len(items) <= maximum)
    return items


def currency(value):
    require(len(value) == 3 and value.isascii() and value.isalpha()
            and value.isupper())


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj)
        obj[key] = value
    return obj


def invalid(_):
    raise ValueError("invalid numeric literal")


def decode(data):
    require(len(data) <= LIMIT)
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=invalid, parse_float=invalid)


def owner(c):
    fields(c, "tenant obligation_id currency destination charge_cents "
              "promise_cents reviewer deadline max_age_seconds")
    strings(c, "tenant obligation_id currency destination reviewer")
    currency(c["currency"])
    number(c["promise_cents"], number(c["charge_cents"], MONEY))
    number(c["deadline"])
    number(c["max_age_seconds"])


def evidence(e, now):
    fields(e, "tenant obligation_id receipt_id revision cents currency "
              "destination status observed_at")
    strings(e, "tenant obligation_id receipt_id currency destination status")
    currency(e["currency"])
    require(e["status"] in ("PENDING", "COMMITTED", "REVERSED"))
    number(e["observed_at"], now)
    number(e["revision"], 2**63 - 1)
    number(e["cents"], MONEY)


def analyze(case):
    fields(case, "id commitment stages")
    strings(case, "id")
    c = case["commitment"]
    owner(c)
    history, output, ids = {}, [], set()
    previous, latest, prior_closed, blocked = -1, -1, False, False
    budget = 0
    for s in array(case["stages"], 1, 1000):
        fields(s, "id as_of snapshot processor_events agent_claims")
        strings(s, "id")
        require(s["id"] not in ids)
        ids.add(s["id"])
        now = number(s["as_of"])
        require(now >= previous)
        previous = now
        snap = s["snapshot"]
        fields(snap, "complete observed_at")
        complete, stamp = snap["complete"], snap["observed_at"]
        require(type(complete) is bool)
        if stamp is not None:
            number(stamp, now)
        require(not complete or stamp is not None)
        claimed = False
        for a in array(s["agent_claims"]):
            fields(a, "id claim observed_at")
            strings(a, "id claim")
            require(a["claim"] in ("OPEN", "CLOSED"))
            number(a["observed_at"], now)
            claimed |= a["claim"] == "CLOSED"

        stale = duplicate = foreign = 0
        higher = False
        for e in array(s["processor_events"]):
            evidence(e, now)
            if any(e[k] != c[k] for k in ("tenant", "obligation_id")):
                foreign += 1
                continue
            key = (e["tenant"], e["obligation_id"], e["receipt_id"])
            rev = e["revision"]
            payload = tuple(e[k] for k in ("status", "cents", "currency", "destination"))
            old = history.get(key)
            if old and rev < old[0]:
                stale += 1
                continue
            latest = max(latest, e["observed_at"])
            if old and rev == old[0]:
                if payload in old[1]:
                    duplicate += 1
                old[1].add(payload)
            else:
                higher |= old is not None
                history[key] = (rev, {payload})
        require(not complete or stamp >= latest)
        fresh = complete and now - stamp <= c["max_age_seconds"]
        budget += len(history)
        require(budget <= 50000)
        receipts, conflicts, wrong = [], [], []
        confirmed = pending = pending_count = 0
        for key, (rev, variants) in sorted(history.items()):
            rid = key[2]
            row = dict(receipt_id=rid, revision=rev)
            if len(variants) != 1:
                conflicts.append(rid)
                row.update(status="CONFLICT", cents=None)
            else:
                status, cents, cur, dest = next(iter(variants))
                row.update(status=status, cents=cents, currency=cur, destination=dest)
                if cur != c["currency"] or dest != c["destination"]:
                    wrong.append(rid)
                elif status == "COMMITTED":
                    confirmed += cents
                elif status == "PENDING":
                    pending += cents
                    pending_count += 1
            receipts.append(row)
        owed = max(0, c["promise_cents"] - confirmed)
        excess = max(0, confirmed - c["promise_cents"])
        proof = fresh and not conflicts and not wrong
        reasons = []
        for condition, reason in (
            (not complete, "INCOMPLETE_SNAPSHOT"),
            (complete and not fresh, "STALE_SNAPSHOT"),
            (conflicts, "REVISION_CONFLICT"), (wrong, "WRONG_SCOPE"),
            (pending_count, "PENDING"), (owed, "OUTSTANDING"), (excess, "EXCESS")
        ):
            if condition:
                reasons.append(reason)
        if higher:
            blocked = False
        if blocked:
            reasons.append("HIGHER_REVISION_REQUIRED")
        closed = not reasons
        if prior_closed and not closed:
            blocked = True
        status = "CLOSED" if closed else "REOPENED" if prior_closed else "HOLD"
        prior_closed = closed
        output.append(dict(
            id=s["id"], as_of=now, status=status, snapshot=snap,
            confirmed_cents=confirmed, pending_cents=pending,
            unresolved_cents=owed, known_outstanding_cents=owed, excess_cents=excess,
            proof_ok=proof, false_closure=claimed and not closed,
            reviewer=None if closed else c["reviewer"],
            deadline=None if closed else c["deadline"],
            overdue=None if closed else now > c["deadline"],
            reasons=reasons, receipts=receipts, stale_count=stale,
            duplicate_count=duplicate, foreign_count=foreign,
            conflicts=conflicts, wrong_scope=wrong))
    return dict(id=case["id"], commitment=c, stages=output)


def reconcile(doc):
    fields(doc, "schema cases")
    require(doc["schema"] == INPUT)
    cases = [analyze(x) for x in array(doc["cases"], 1, 100)]
    require(len({x["id"] for x in cases}) == len(cases))
    require(sum(len(s["receipts"]) for x in cases for s in x["stages"]) <= 50000)
    return dict(schema=REPORT, cases=cases)


def fixtures():
    c = dict(tenant="shop", obligation_id="order-1", currency="USD",
             destination="card-01", charge_cents=15000, promise_cents=8000,
             reviewer="owner-review", deadline=120, max_age_seconds=20)

    def event(rid, cents, rev=1, status="COMMITTED", at=100, **changes):
        e = dict(tenant="shop", obligation_id="order-1", receipt_id=rid,
                 currency="USD", destination="card-01", cents=cents,
                 revision=rev, status=status, observed_at=at)
        e.update(changes)
        return e

    def stage(name, now, events, claim=False, complete=True, stamp=None):
        claims = [dict(id="agent", claim="CLOSED", observed_at=now)] if claim else []
        return dict(id=name, as_of=now, processor_events=events, agent_claims=claims,
                    snapshot=dict(complete=complete, observed_at=(
                        now if complete and stamp is None else stamp)))

    def case(name, *stages):
        return dict(id=name, commitment=c.copy(), stages=list(stages))

    first = event("r1", 5000)
    settled = event("r2", 3000, 2, at=110)
    reversal = event("r2", 3000, 3, "REVERSED", 130)
    fix = event("r2", 3000, 4, at=150)
    exact = event("r1", 8000)
    foreign = event("r1", 11000, tenant="other")
    return dict(schema=INPUT, cases=[
        case("main",
             stage("pending", 100, [first, event("r2", 3000, status="PENDING")], True),
             stage("settled", 110, [settled]),
             stage("reversed", 130, [reversal], True),
             stage("replayed", 140, [settled, reversal], True),
             stage("corrected", 150, [fix]),
             stage("final-replay", 160, [fix])),
        case("excess", stage("over", 100, [event("r1", 11000)])),
        case("isolation", stage("mixed", 100, [exact, foreign])),
        case("foreign", stage("foreign-only", 100, [foreign], True)),
        case("recipient", stage("wrong", 100, [event("r1", 8000, destination="card-02")])),
        case("conflict", stage("disputed", 100, [first, event("r2", 3000),
                                                 event("r2", 4000)], True),
             stage("fixed", 110, [settled])),
        case("missing", stage("partial", 100, [exact], True, False)),
        case("stale", stage("old", 130, [exact], True, stamp=100)),
        case("control", stage("normal", 100, [exact]))])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--demo", action="store_true")
    modes.add_argument("--export", action="store_true")
    modes.add_argument("--reconcile", metavar="PATH")
    modes.add_argument("--benchmark", type=int, metavar="N")
    args = parser.parse_args()
    try:
        if args.reconcile is not None:
            if args.reconcile == "-":
                data = sys.stdin.buffer.read(LIMIT + 1)
            else:
                with open(args.reconcile, "rb") as stream:
                    data = stream.read(LIMIT + 1)
            result = reconcile(decode(data))
        elif args.benchmark is not None:
            n = args.benchmark
            require(1 <= n <= 10000)
            case = fixtures()["cases"][0]
            start = time.perf_counter()
            for _ in range(n):
                analyze(case)
            elapsed = time.perf_counter() - start
            result = dict(elapsed_seconds=elapsed, cases_per_second=n / max(elapsed, 1e-12))
        else:
            result = fixtures() if args.export else reconcile(fixtures())
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, OSError, RecursionError, OverflowError):
        print("recovery: invalid or unreadable input", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
