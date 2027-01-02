# Offline freshness-bound CFA review

SPDX-License-Identifier: MIT

Place both Python files beside the unchanged CFA modules. Use Python 3.13
and the standard library. Only built-in synthetic fixtures are supported.

## Windows PowerShell demo

Run from that directory with a new database filename. The trusted host
creates the incident and binds its evidence for 60 seconds.

    python -B -S -c "import time,cfa_resume as r,cfa_fresh as f; p='demo.db'; r.initialize(p,'incident','verified'); t=int(time.time()); f.bind(p,'incident',1,t,t+60)"

The user-facing assessment entry point is

    python -B -S cfa_fresh.py --db demo.db --case-id incident

Repeat before expiry for zero additional probe charges. Repeat after
60 seconds for a claim-free hold. Only the host can renew evidence,
by publishing a newer revision and binding it separately.

    python -B -S -c "import time,cfa_resume as r,cfa_fresh as f; p='demo.db'; r.publish(p,'silent',2); t=int(time.time()); f.bind(p,'incident',2,t,t+60)"
    python -B -S cfa_fresh.py --db demo.db --case-id incident
    python -B -S -m unittest -v test_cfa_fresh

The silent fixture should request host evidence without issuing a question.
Every assessment denies action. Invalid CLI options are rejected by argparse.

## Contract and limits

The host owns the database, path selection, Python environment, clock and
binding API. Expose only the assessment interface to clients. Python and
SQLite provide no privilege separation here. Never accept client clocks,
lease parameters or arbitrary database paths through a service.

Times are nonnegative signed 64-bit integer Unix seconds. The interval
includes its start and excludes its end. A binding is immutable for its
revision. Publication immediately breaks the revision match. Revocation
is permanent. Valid clock samples advance a durable maximum even on
expiry, an unbound review or a rolled-back assessment. Lower times hold.

One immediate transaction serializes publication and review. A savepoint
discards unsuccessful assessment writes while retaining the clock maximum.
Already executed synthetic reads cannot be undone. Stale entry performs
no probes. Freshness is assessed at the last clock sample before commit.
Commit delay, delivery delay and later use can outlive that sample.

Assumes intact trusted local storage, successful commits and a trustworthy
clock. File restoration, failed commits, crashes before commit and clock
changes between samples defeat stronger guarantees. Existing journals
remain usable only under host-attested validity. Older clients ignore the
lease entirely. There is no migration or enforcement for those clients.

The controlled test compares naive replay and guarded review on the same
expired revision. It claims no advantage over correctly implemented native
TTL enforcement. No live evidence, network access or action is involved.

## Reproduction checks

Run the independent fresh-process consumer alongside the focused suites:

    python -B -S -m unittest -q test_cfa_fresh test_fresh_client test_cfa_review test_review_consistency test_cfa_resume

All 32 tests passed on Windows with Python 3.13. The tests use temporary
synthetic incidents. They include an expiry between probes and an attempted
clock rewind in a new process. A hold reports zero **committed** turns and
charges from this attempt, not a guarantee that no CPU work occurred.
The persisted clock maximum covers valid samples, not elapsed time while
a host was offline. A fresh read is needed before using an earlier result.
There is no timer pushing retractions to clients that never return.
