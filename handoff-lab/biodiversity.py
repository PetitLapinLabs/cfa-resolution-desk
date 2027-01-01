"""Independent, read-only SQLite evidence projection."""
import argparse
import json
import sqlite3
import sys
from contextlib import closing

INPUT = "cfa.recovery.input/v1"
LIMIT, MONEY, CLOCK = 4_000_000, 10**12, 253402300799
REQUIRED = frozenset(("ledger", "processor"))
SCOPE = "tenant obligation_id currency destination promise_cents".split()
FACTS = "confirmed_cents pending_cents pending_count excess_cents known_outstanding_cents conflicts wrong_scope proof_ok eligible".split()
EVENT = "tenant obligation_id receipt_id revision cents currency destination status observed_at"

SQL = """
WITH ranked AS (
 SELECT *, max(revision) OVER (
   PARTITION BY tenant,obligation_id,receipt_id ORDER BY seq
   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS seen
 FROM events
), heads AS (
 SELECT tenant,obligation_id,receipt_id,max(revision) revision
 FROM events GROUP BY tenant,obligation_id,receipt_id
), variants AS (
 SELECT DISTINCT tenant,obligation_id,receipt_id,revision,status,cents,currency,destination
 FROM events JOIN heads USING(tenant,obligation_id,receipt_id,revision)
), receipts AS (
 SELECT receipt_id,count(*) n,min(status) status,min(cents) cents,
        min(currency)=:currency AND min(destination)=:destination AS matched
 FROM variants GROUP BY tenant,obligation_id,receipt_id
), totals AS (
 SELECT count(*) size,
   coalesce(sum(n>1),0) conflicts,
   coalesce(sum(n=1 AND NOT matched),0) wrong_scope,
   coalesce(sum(CASE WHEN n=1 AND matched AND status='COMMITTED' THEN cents ELSE 0 END),0) confirmed_cents,
   coalesce(sum(CASE WHEN n=1 AND matched AND status='PENDING' THEN cents ELSE 0 END),0) pending_cents,
   coalesce(sum(n=1 AND matched AND status='PENDING'),0) pending_count,
   (SELECT max(observed_at) FROM ranked WHERE revision=seen) latest
 FROM receipts
), quality AS (
 SELECT *,max(0,confirmed_cents-:promise_cents) excess_cents,
   max(0,:promise_cents-confirmed_cents) known_outstanding_cents,
   :complete AND :as_of-:stamp<=:max_age_seconds
   AND conflicts=0 AND wrong_scope=0 AS proof_ok
 FROM totals
)
SELECT *,proof_ok AND pending_count=0 AND confirmed_cents=:promise_cents AS eligible
FROM quality
"""


def check(condition):
    if not condition:
        raise ValueError("invalid evidence")


def shape(obj, keys, texts=""):
    check(type(obj) is dict and set(obj) == set(keys.split()))
    for key in texts.split():
        x = obj[key]
        check(type(x) is str and 1 <= len(x) <= 128 and x.strip() == x and x.isprintable())
    if "currency" in obj:
        x = obj["currency"]
        check(len(x) == 3 and all("A" <= ch <= "Z" for ch in x))


def integer(x, ceiling=CLOCK):
    check(type(x) is int and 0 <= x <= ceiling)
    return x


def rows(xs, low=0, high=10000):
    check(type(xs) is list and low <= len(xs) <= high)
    return xs


def decode(data):
    def pairs(items):
        result = dict(items)
        check(len(result) == len(items))
        return result

    def reject(_):
        raise ValueError("invalid number")

    check(len(data) <= LIMIT)
    return json.loads(data.decode("utf-8"), object_pairs_hook=pairs,
                      parse_float=reject, parse_constant=reject)


def snapshot(s, now):
    shape(s, "complete observed_at")
    check(type(s["complete"]) is bool)
    stamp = s["observed_at"]
    if stamp is not None:
        integer(stamp, now)
    check(not s["complete"] or stamp is not None)
    return stamp


def project(doc):
    shape(doc, "schema cases")
    check(doc["schema"] == INPUT)
    result, case_ids, budget = [], set(), 0
    for case in rows(doc["cases"], 1, 100):
        shape(case, "id commitment stages", "id")
        check(case["id"] not in case_ids)
        case_ids.add(case["id"])
        c = case["commitment"]
        shape(c, "tenant obligation_id currency destination charge_cents promise_cents reviewer deadline max_age_seconds",
              "tenant obligation_id currency destination reviewer")
        integer(c["promise_cents"], integer(c["charge_cents"], MONEY))
        integer(c["deadline"])
        integer(c["max_age_seconds"])
        stages, ids, previous = [], set(), -1
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY," + EVENT.replace(" ", ",") + ")")
            for s in rows(case["stages"], 1, 1000):
                shape(s, "id as_of snapshot processor_events agent_claims", "id")
                now = integer(s["as_of"])
                check(now > previous and s["id"] not in ids)
                previous = now
                ids.add(s["id"])
                snap = s["snapshot"]
                stamp = snapshot(snap, now)
                for a in rows(s["agent_claims"]):
                    shape(a, "id claim observed_at", "id claim")
                    check(a["claim"] in ("OPEN", "CLOSED"))
                    integer(a["observed_at"], now)
                for e in rows(s["processor_events"]):
                    shape(e, EVENT, "tenant obligation_id receipt_id currency destination status")
                    integer(e["revision"], 2**63 - 1)
                    integer(e["cents"], MONEY)
                    integer(e["observed_at"], now)
                    check(e["status"] in ("PENDING", "COMMITTED", "REVERSED"))
                    if all(e[k] == c[k] for k in ("tenant", "obligation_id")):
                        db.execute("INSERT INTO events VALUES(NULL,?,?,?,?,?,?,?,?,?)",
                                   tuple(e[k] for k in EVENT.split()))
                r = dict(db.execute(SQL, dict(c, as_of=now, stamp=stamp,
                                              complete=snap["complete"])).fetchone())
                budget += r.pop("size")
                latest = r.pop("latest")
                check(budget <= 50000 and (not snap["complete"] or latest is None or stamp >= latest))
                for k in ("proof_ok", "eligible"):
                    r[k] = bool(r[k])
                stages.append(dict(r, id=s["id"], as_of=now, snapshot=snap))
        result.append(dict(id=case["id"], commitment=c, stages=stages))
    return dict(schema="cfa.biodiversity.projection/v1", cases=result)


def corroborate(observations, commitment, now):
    """Owner supplies trusted identities, scope, clock and freshness policy."""
    integer(now)
    age = integer(commitment["max_age_seconds"])
    scope = {k: commitment[k] for k in SCOPE}
    seen, fresh = {}, {}
    issues = set()
    for o in rows(observations):
        shape(o, "source_id implementation_id scope as_of snapshot projection",
              "source_id implementation_id")
        source = o["source_id"]
        check(source in REQUIRED)
        shape(o["scope"], " ".join(SCOPE), "tenant obligation_id currency destination")
        integer(o["scope"]["promise_cents"], MONEY)
        at = integer(o["as_of"], now)
        stamp = snapshot(o["snapshot"], at)
        p = o["projection"]
        shape(p, " ".join(FACTS))
        for k in FACTS[:-2]:
            integer(p[k], 50000 * MONEY)
        check(type(p["proof_ok"]) is bool and type(p["eligible"]) is bool)
        signature = (o["scope"], at, o["snapshot"], p)
        if seen.setdefault(source, signature) != signature:
            issues.add("SOURCE_DISAGREEMENT")
        if o["scope"] != scope or at != now:
            issues.add("SCOPE_OR_TIME_MISMATCH")
        elif not o["snapshot"]["complete"] or now - stamp > age:
            issues.add("STALE_OR_INCOMPLETE")
        else:
            fresh[source] = p
    if REQUIRED - seen.keys():
        issues.add("MISSING_SOURCE")
    if len({tuple(p[k] for k in FACTS) for p in fresh.values()}) > 1:
        issues.add("CONTRADICTION")
    if any(not p["proof_ok"] for p in fresh.values()):
        issues.add("UNPROVEN")
    return dict(verdict="REVIEW" if issues else "CORROBORATED",
                reason=sorted(issues) or ["FRESH_MATCH"],
                distinct_sources=len(seen), fresh_sources=len(fresh))


def feed(reversed_receipt=False):
    c = dict(tenant="shop", obligation_id="order-1", currency="USD", destination="card-01",
             charge_cents=15000, promise_cents=8000, reviewer="owner-review",
             deadline=120, max_age_seconds=20)
    events = []
    for rid, amount, rev, status, at in [
        ("r1", 5000, 1, "COMMITTED", 100), ("r2", 3000, 2, "COMMITTED", 110),
        ("r2", 3000, 3, "REVERSED", 130)][:3 if reversed_receipt else 2]:
        events.append(dict({k: c[k] for k in SCOPE[:-1]}, receipt_id=rid,
                           cents=amount, revision=rev, status=status, observed_at=at))
    stage = dict(id="view", as_of=140, snapshot=dict(complete=True, observed_at=140),
                 processor_events=events, agent_claims=[])
    return dict(schema=INPUT, cases=[dict(id="demo", commitment=c, stages=[stage])])


def demo():
    c = feed()["cases"][0]["commitment"]

    def observation(source, reverse):
        r = project(feed(reverse))["cases"][0]["stages"][0]
        return dict(source_id=source, implementation_id="sqlite",
                    scope={k: c[k] for k in SCOPE}, as_of=140, snapshot=r["snapshot"],
                    projection={k: r[k] for k in FACTS})

    old = observation("ledger", False)
    replica = dict(old, implementation_id="recorded-synthetic",
                   projection=dict(zip(FACTS, (8000, 0, 0, 0, 0, 0, 0, True, True))))
    current = observation("processor", True)
    match = observation("processor", False)
    scenarios = dict(shared_old=[old, replica], reversal=[old, replica, current],
                     matching=[old, match], missing=[old], repeated=[old, replica, replica])
    return {k: dict(observations=v, result=corroborate(v, c, 140))
            for k, v in scenarios.items()}


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--project", metavar="PATH")
    group.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    try:
        if args.demo:
            output = demo()
        else:
            if args.project == "-":
                data = sys.stdin.buffer.read(LIMIT + 1)
            else:
                with open(args.project, "rb") as stream:
                    data = stream.read(LIMIT + 1)
            output = project(decode(data))
        print(json.dumps(output, sort_keys=True, allow_nan=False))
        return 0
    except (ValueError, TypeError, OSError, RecursionError, OverflowError, sqlite3.Error):
        print('{"error":"invalid or unreadable input"}', file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
