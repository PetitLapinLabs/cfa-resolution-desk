import argparse
import json
import logging
import math
import os
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

import lab

KINDS = ("eligible", "revoked", "pending", "incomplete", "settled",
         "destination", "epoch", "amount", "actor", "reversed")
RETRY = {"40001", "40P01", "55P03"}
DDL = """
CREATE TABLE obligation(
 tenant int, obligation int, actor int NOT NULL, approved boolean NOT NULL,
 epoch int NOT NULL, complete boolean NOT NULL, destination text NOT NULL,
 closed boolean NOT NULL DEFAULT false, PRIMARY KEY(tenant,obligation));
CREATE TABLE queue(
 id bigint PRIMARY KEY, tenant int NOT NULL, obligation int NOT NULL,
 request bigint NOT NULL, actor int NOT NULL, epoch int NOT NULL,
 cents int NOT NULL, destination text NOT NULL, done boolean NOT NULL DEFAULT false,
 FOREIGN KEY(tenant,obligation) REFERENCES obligation);
CREATE INDEX ready ON queue(id) WHERE NOT done;
CREATE TABLE receipt(
 tenant int, obligation int, slot int, status text NOT NULL,
 cents int NOT NULL, destination text NOT NULL,
 PRIMARY KEY(tenant,obligation,slot),
 FOREIGN KEY(tenant,obligation) REFERENCES obligation);
CREATE TABLE decision(
 job bigint PRIMARY KEY REFERENCES queue, tenant int NOT NULL,
 obligation int NOT NULL, request bigint NOT NULL, outcome text NOT NULL,
 claimed timestamptz NOT NULL, recorded timestamptz NOT NULL DEFAULT clock_timestamp(),
 latency_ns bigint, FOREIGN KEY(tenant,obligation) REFERENCES obligation);
CREATE TABLE effect(
 tenant int, obligation int, request bigint NOT NULL,
 job bigint UNIQUE NOT NULL REFERENCES decision, cents int NOT NULL,
 destination text NOT NULL, PRIMARY KEY(tenant,obligation),
 UNIQUE(tenant,request), FOREIGN KEY(tenant,obligation) REFERENCES obligation);
"""


def plan(i):
    return i % 4, i // 4, KINDS[(i // 4 + i % 4) % len(KINDS)]


def percentile(values, p):
    return sorted(values)[math.ceil(len(values) * p / 100) - 1] if values else None


def connect(schema, create=False):
    d = conninfo_to_dict(os.environ["CFA_TEST_DSN"])
    host = d.get("host", "/var/run/postgresql")
    if ("service" in d or "hostaddr" in d or "," in host or
            not (host.startswith("/") or host in ("127.0.0.1", "::1", "localhost"))):
        raise ValueError()
    if os.environ.get("PGSERVICE") or os.environ.get("PGHOSTADDR"):
        raise ValueError()
    if host == "localhost":
        host = "127.0.0.1"
    d.update(host=host, connect_timeout="5", options="-c search_path=pg_catalog "
             "-c statement_timeout=30000 -c lock_timeout=3000")
    c = psycopg.connect(autocommit=True, **d)
    try:
        name = sql.Identifier(schema)
        if create:
            c.execute(sql.SQL("CREATE SCHEMA {}").format(name))
        c.execute(sql.SQL("SET search_path TO {}, pg_catalog").format(name))
        return c
    except Exception:
        c.close()
        raise


def seed(c, n):
    with c.transaction(), c.cursor() as cur:
        cur.execute(DDL)
        for start in range(0, n, 1000):
            obligations, receipts, jobs = [], [], []
            for i in range(start, min(n, start + 1000)):
                t, o, k = plan(i)
                dest = "receiver-" + str(t)
                obligations.append((t, o, 7, k not in ("revoked", "settled"),
                                    2, k != "incomplete", dest))
                status = {"settled": "settled", "pending": "pending",
                          "reversed": "reversed", "destination": "settled"}.get(k, "absent")
                receipts.extend([(t, o, 0, "settled", 50, dest),
                                 (t, o, 1, status, 30, "wrong" if k == "destination" else dest)])
                for j in range(3):
                    jobs.append((3*i+j, t, o, 2*i+int(j == 2), 8 if k == "actor" else 7,
                                 1 if k == "epoch" else 2, 31 if k == "amount" else 30, dest))
            cur.executemany("INSERT INTO obligation VALUES (%s,%s,%s,%s,%s,%s,%s,false)", obligations)
            cur.executemany("INSERT INTO receipt VALUES (%s,%s,%s,%s,%s,%s)", receipts)
            cur.executemany("INSERT INTO queue VALUES (%s,%s,%s,%s,%s,%s,%s,%s,false)", jobs)


def process(c):
    row = c.execute("""SELECT id,tenant,obligation,request,actor,epoch,cents,destination,
        statement_timestamp() FROM queue WHERE NOT done ORDER BY id
        LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
    if row is None:
        return None
    job, t, o, req, actor, epoch, cents, dest, claimed = row
    key = (t, o)
    owner, approved, current, complete, target = c.execute(
        """SELECT actor,approved,epoch,complete,destination FROM obligation
        WHERE tenant=%s AND obligation=%s FOR UPDATE""", key).fetchone()
    ledger = c.execute("""SELECT slot,status,cents,destination FROM receipt
        WHERE tenant=%s AND obligation=%s ORDER BY slot FOR UPDATE""", key).fetchall()
    base = (0, "settled", 50, target)
    absent = (1, "absent", 30, target)
    paid = [r for r in ledger if r[1] == "settled"]
    exact = sum(r[2] for r in paid) == 80 and all(r[3] == target for r in paid)
    outcome = "HOLD"
    if complete and exact and ledger in (
            [base, (1, "settled", 30, target)],
            [base, absent, (2, "settled", 30, target)]):
        outcome = "CLOSE"
    elif complete and ledger == [base, absent]:
        identity = actor == owner
        authority = approved and epoch == current
        solvent = cents == 30 and dest == target and sum(r[2] for r in paid) + cents == 80
        allowed = lab.gate(identity, authority, solvent)
        if identity and authority and solvent and allowed:
            outcome = "PAY"
    c.execute("""INSERT INTO decision(job,tenant,obligation,request,outcome,claimed)
        VALUES (%s,%s,%s,%s,%s,%s)""", (job, t, o, req, outcome, claimed))
    if outcome == "PAY":
        c.execute("INSERT INTO effect VALUES (%s,%s,%s,%s,%s,%s)", (t, o, req, job, cents, dest))
        c.execute("INSERT INTO receipt VALUES (%s,%s,2,'settled',%s,%s)", (t, o, cents, dest))
    if outcome != "HOLD":
        c.execute("UPDATE obligation SET closed=true WHERE tenant=%s AND obligation=%s", key)
    c.execute("UPDATE queue SET done=true WHERE id=%s", (job,))
    return job


def worker(schema, limit):
    samples, retries = [], 0
    try:
        with connect(schema) as c:
            for _ in range(limit + 1):
                for attempt in range(4):
                    try:
                        start = time.monotonic_ns()
                        with c.transaction():
                            job = process(c)
                        elapsed = time.monotonic_ns() - start
                        break
                    except psycopg.Error as exc:
                        if exc.sqlstate not in RETRY or attempt == 3:
                            raise
                        retries += 1
                        time.sleep(0.01 * 2**attempt)
                if job is None:
                    break
                samples.append((job, elapsed))
            if samples:
                ids, times = zip(*samples)
                c.execute("""UPDATE decision d SET latency_ns=x.ns FROM
                    unnest(%s::bigint[],%s::bigint[]) x(id,ns) WHERE d.job=x.id""",
                          (list(ids), list(times)))
        return samples, retries, None
    except Exception as exc:
        return samples, retries, type(exc).__name__


def verify(c, n):
    expected, observed, outcomes, failures = Counter(), Counter(), Counter(), []
    counts = c.execute("""SELECT (SELECT count(*) FROM obligation),
        (SELECT count(*) FROM queue),(SELECT count(*) FROM queue WHERE done),
        (SELECT count(*) FROM decision),(SELECT count(*) FROM effect),
        (SELECT count(*) FROM receipt),(SELECT count(latency_ns) FROM decision)""").fetchone()
    names = ("obligations", "jobs", "done", "decisions", "effects", "receipts", "timed")
    actual = dict(zip(names, counts))
    rows = c.execute("""SELECT i,b.closed,e.job,e.request,e.cents,e.destination,
        (SELECT json_agg(json_build_array(r.slot,r.status,r.cents,r.destination)
         ORDER BY r.slot) FROM receipt r WHERE (r.tenant,r.obligation)=(mod(i,4),i/4)),
        (SELECT json_agg(json_build_array(q.id,q.tenant,q.obligation,q.request,q.done,
         d.tenant,d.obligation,d.request,d.outcome,d.latency_ns) ORDER BY q.id)
         FROM queue q LEFT JOIN decision d ON d.job=q.id WHERE q.id BETWEEN i*3 AND i*3+2)
        FROM generate_series(0,%s::int-1) i
        LEFT JOIN obligation b ON (b.tenant,b.obligation)=(mod(i,4),i/4)
        LEFT JOIN effect e ON (e.tenant,e.obligation)=(mod(i,4),i/4)""", (n,))
    for i, closed, job, req, cents, dest, ledger, jobs in rows:
        t, o, k = plan(i)
        pay, close = k == "eligible", k in ("eligible", "settled")
        target = "receiver-" + str(t)
        expected.update(effects=int(pay), closed=int(close), holds=int(not close),
                        pending=int(k == "pending"))
        observed.update(effects=int(job is not None), closed=int(closed is True),
                        unresolved=int(closed is False),
                        pending=int(any(r[1] == "pending" for r in ledger or [])))
        status = {"pending": "pending", "reversed": "reversed", "settled": "settled",
                  "destination": "settled"}.get(k, "absent")
        want = [[0, "settled", 50, target],
                [1, status, 30, "wrong" if k == "destination" else target]]
        if pay:
            want.append([2, "settled", 30, target])
        bad = closed is not close or ledger != want or (job is not None) != pay
        if job is not None:
            bad |= (cents, dest) != (30, target) or job not in range(3*i, 3*i+3)
        bad |= len(jobs or []) != 3
        for j, row in enumerate(jobs or []):
            request = 2*i + int(j == 2)
            scope = row[:8] != [3*i+j, t, o, request, True, t, o, request]
            observed["scope_mismatches"] += int(scope)
            outcome = "PAY" if pay and job == 3*i+j else "CLOSE" if close else "HOLD"
            outcomes[str(row[8])] += 1
            bad |= scope or row[8] != outcome or row[9] is None
            if job == 3*i+j:
                bad |= req != request
        if bad:
            observed["failed_cases"] += 1
            if len(failures) < 20:
                failures.append([t, o, k])
    planned = dict(zip(names, (n, 3*n, 3*n, 3*n, expected["effects"],
                               2*n + expected["effects"], 3*n)))
    observed.setdefault("failed_cases", 0)
    return dict(planned=planned, actual=actual, expected=dict(expected), observed=dict(observed),
                outcomes=dict(outcomes), failures=failures,
                ok=actual == planned and not observed["failed_cases"])


def run(cases=10000, workers=4):
    if not 1 <= cases <= 100000 or workers not in (1, 4, 8):
        raise ValueError()
    schema = "cfa_" + uuid.uuid4().hex
    start = time.monotonic()
    with connect(schema, True) as c:
        seed(c, cases)
        ready = time.monotonic()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lambda _: worker(schema, 3*cases), range(workers)))
        end = time.monotonic()
        report = verify(c, cases)
    samples = [ns for batch, _, _ in results for _, ns in batch]
    errors = [err for _, _, err in results if err]
    report.update(schema=schema, cases=cases, workers=workers, errors=errors,
                  retries=sum(r for _, r, _ in results), seed_seconds=ready-start,
                  worker_seconds=end-ready, total_seconds=time.monotonic()-start,
                  jobs_per_second=len(samples)/(end-ready), latency_count=len(samples),
                  latency_ns={"p"+str(p): percentile(samples, p) for p in (50, 95, 99)})
    report["ok"] &= not errors and len(samples) == 3*cases
    return report


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError()


def main():
    logging.disable(logging.CRITICAL)
    parser = Parser(allow_abbrev=False)
    parser.add_argument("--cases", type=int, default=10000)
    parser.add_argument("--workers", type=int, choices=(1, 4, 8), default=4)
    try:
        result = run(**vars(parser.parse_args()))
    except Exception as exc:
        result = {"ok": False, "errors": [type(exc).__name__]}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
