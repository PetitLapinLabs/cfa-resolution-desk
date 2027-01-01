# PostgreSQL CFA synthetic load harness

Use Python 3.11+, PostgreSQL, the existing pinned lab.py and its CFA
dependencies, and psycopg==3.3.11.

Set CFA_TEST_DSN through the environment using a caller-owned local test
database. Prefer an explicit Unix socket directory in the DSN. Explicit
loopback TCP hosts are also supported. The database role needs CREATE
SCHEMA permission. Use a dedicated test role and trusted local PostgreSQL
configuration.

The harness starts no services and calls no external payment processor.
All amounts are synthetic integer cents.

## Commands

    python -m pip install "psycopg[binary]==3.3.11"
    python -m unittest -v test_scale_pg
    python scale_pg.py --cases 10000 --workers 1
    python scale_pg.py --cases 10000 --workers 4
    python scale_pg.py --cases 10000 --workers 8

The default is 10000 cases with four workers. Cases must be between 1
and 100000 inclusive. Worker counts are restricted to 1, 4 and 8.

The pure tests run without a database. Integration tests skip when
CFA_TEST_DSN is absent. They use actual PostgreSQL connections.

Each invocation creates a fresh random schema. No cleanup or destructive
SQL is performed. Retained schemas consume disk space. Manage retention
separately in the test database.

## Workload

Four synthetic tenants reuse external obligation IDs. Each obligation
has three deliveries with request IDs A, A and B. The order in which
workers acquire the obligation lock can vary.

Each case starts with a settled 50-cent receipt and a second receipt
representing the remaining 30 cents.

| Fixture | Expected residual effects | Final state |
| --- | ---: | --- |
| Eligible | 1 | Closed |
| Revoked | 0 | Held |
| Pending | 0 | Held |
| Incomplete | 0 | Held |
| Already settled after revoke | 0 | Closed |
| Wrong receipt destination | 0 | Held |
| Stale grant epoch | 0 | Held |
| Wrong requested amount | 0 | Held |
| Wrong actor | 0 | Held |
| Reversed receipt | 0 | Held |

At 10000 cases the expected totals are 30000 completed jobs, 30000
decisions, 1000 effects, 2000 closed obligations and 8000 unresolved
obligations. Of the unresolved obligations, 1000 have pending receipts.

Expected decision counts are 1000 PAY, 5000 CLOSE and 24000 HOLD.

## Transaction model

Each worker owns one connection with an explicit schema search path.
It claims one queue row using FOR UPDATE SKIP LOCKED, locks the composite
tenant and obligation row, and reads the receiver ledger under lock.

The worker checks current authority, identity, epoch, completeness,
destination and cumulative cents. It invokes the existing lab.gate on
the eligible ledger path. Explicit local checks remain mandatory even
when the gate permits an action.

An exact settled ledger permits reconciliation after revocation.
Pending, reversed and inconsistent receipts remain unresolved.

The decision, synthetic effect, new receipt, closure and queue completion
commit together. The effect primary key bounds payment per obligation.
The tenant and request uniqueness constraint also prevents request reuse.

All writers must follow the obligation locking protocol. The harness
does not simulate an independent external ledger writer.

Connection timeout is five seconds, statement timeout is 30 seconds,
and lock timeout is three seconds. SQLSTATE 40001, 40P01 and 55P03
receive up to three retries after the initial attempt. Each worker also
has a finite iteration bound.

## Verification and reporting

The CLI emits one JSON object. Success exits zero. Invalid arguments,
database failures, worker errors and oracle mismatches exit nonzero.
Exception reporting uses class names only.

The oracle derives expected outcomes from the deterministic case index.
It checks each obligation, receipt sequence, effect, request association,
queue completion, decision scope and closure individually. It also checks
database counts against planned counts. The failure sample is limited
to 20 composite obligation identifiers and fixture names.

The report includes the retained schema identifier, planned and observed
counts, decision outcomes, retries, errors, durations and throughput.

Worker throughput is completed jobs divided by elapsed worker-phase
wall time, including connection setup and timing persistence.

Latency samples use monotonic nanoseconds from immediately before the
successful transaction attempt through commit return. Failed attempts,
retry backoff and empty claims are excluded. Percentiles use nearest
rank, selecting sorted sample number ceil(p * count / 100), one-based.

Claim and decision timestamps are persisted in the business transaction.
Workers persist measured commit-inclusive latencies in a separate batch
after processing. A crash between commit and timing persistence can leave
missing latency values. Verification treats missing values as a failure.

## Limits

This measures synthetic internal transactions in one PostgreSQL database.
There is no real money, external payment effect, distributed atomicity,
processor exactly-once guarantee, crash recovery benchmark, HA test or
production readiness claim.

Results depend on PostgreSQL configuration, storage, CPU, connection
overhead and concurrent database activity. Compare runs on equivalent
infrastructure.

## Validation history

A first live-database smoke test failed in the verifier, not the Python syntax checks. A PostgreSQL modulo expression conflicted with psycopg's bound-parameter syntax. After moving it to the SQL mod function, all three database worker configurations and the pure checks passed on PostgreSQL 16.2 with psycopg 3.3.11.

This is intentionally an **80-cent fixture**, not the $80 demo. Delivery throughput is not the number of reconciled accounts per second. Every delivery is marked done, including decisions to hold. Pending obligations require a future recheck service. External request IDs A and B are unique across obligations; only obligation IDs are reused across tenants in this workload.

The rule that creates an effect also requires all three local predicates. An exhaustive check of the eight true/false triples with this pinned gate returned exactly the conjunction of the three. The gate has not demonstrated incremental value over those local predicates here. The timers measure the queue and receiver combined, not an improvement attributable to the gate.
