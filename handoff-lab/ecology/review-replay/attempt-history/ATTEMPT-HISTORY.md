# Additive attempt history

Standalone reader for CFA Review Replay v2. The published commit
`c07fe6b3274d6bb3865dbef3099573bc3ce13d8e` remains unchanged.

```sh
python attempt_history.py --demo
python attempt_history.py --input history.json
python -m unittest -v test_attempt_history
```

The reader consumes one local UTF-8 JSON envelope containing two separate
records. `demo()` provides the minimal completed-empty example.

## Contract

- `owner.scope` pins nonempty string values for `run`, `work`, `commit`,
  `artifact`, `revision` and `head`.
- `owner.attempts` is the authoritative ordered inventory from 1 through N.
  Each entry contains `attempt`, `status`, `page_count` and `job_count`.
  Counts are nonnegative integers supplied independently of exported pages.
- `host.before` and `host.after` must both equal the pinned scope.
- `host.attempts` contains `scope`, `attempt`, `status` and `pages` per
  attempt. Each page contains `scope`, `attempt`, `index` and `jobs`.
  Page indices start at 1. Each job contains string `id` and `status`.
  Job IDs must be unique within an attempt.
- Attempt success is `completed`. Job success is `success`. Adverse states
  are `failed`, `cancelled`, `timed_out` and `blocked`. Unknown states
  escalate.
- `owner.acknowledged` and `host.receipt.reviewed` must contain the same
  unique identities, each with `run`, `attempt` and `job`. A null job
  identifies an attempt-level adverse event. `host.receipt.scope` must
  match the pinned scope. An explicit empty reviewed list means known
  empty history. A null receipt means unknown history and escalates.

Unknown fields and duplicate JSON keys fail closed.

## Decisions

`NO_NEW_OBJECTION` exits 0. `ESCALATE` exits 1 and includes reason codes.
Neither decision grants approval. The output retains observed adverse
identities, including reviewed events. A later successful attempt never
erases an earlier failure.

An explicitly completed empty attempt can clear the history check.
A blocked head always escalates, including after acknowledgment.
Any blocked attempt with zero jobs escalates with `BLOCKED_EMPTY`, even
when acknowledged and followed by a successful attempt. Malformed pages
or jobs trigger `INVALID_SHAPE` while validation continues to retain
adverse identities from subsequent valid objects.

The model assumes independently trusted owner inventory and host export,
including receipt provenance and completeness. It performs no origin
authentication, network access, publication or external action. It makes
no claim about actual GitHub behavior.

## Test report and comparison

The original ten unittest methods cover completed and empty histories, blocked empty,
missing and duplicate pages, mixed scope, stale revision, prior failures,
acknowledgment controls, repeated job IDs, inventory mismatch, gaps,
unknown receipts and strict parsing. Two additional regression methods
cover acknowledged prior blocked-empty attempts followed by success and
preservation of later adverse identities after malformed pages or jobs.

Expected outcomes include the following.

| Fixture | Reader | Informed native control |
|---|---|---|
| Complete success | No new objection | Same |
| Completed empty | No new objection | Same |
| Blocked empty | Escalate | Same |
| Acknowledged prior blocked empty with green head | Escalate | Same |
| Malformed earlier page or job with later adverse | Escalate, retain identity | Same |
| Missing or duplicate page | Escalate | Same |
| Mixed scope or changed revision | Escalate | Same |
| Green head with unreviewed failure | Escalate | Same |
| Exact reviewed prior failure | No new objection | Same |
| Independent unreviewed failure | Escalate | Same |
| Inventory or receipt mismatch | Escalate | Same |

The native control independently checks page coverage using sorted
enumeration. It shares the remaining validation and decision logic.
Consequently this is a partial comparison, not an independently
implemented end-to-end baseline. Expected ties establish no advantage.

All 12 unittest methods passed on Windows with Python 3.13 (0.004s
for the suite). `--demo` returned `NO_NEW_OBJECTION` with no reasons
or adverse findings. The native sorted-coverage and set-coverage
variants agreed on the decision in tests. They share logic, so the
comparison establishes neither an independently implemented whole
baseline nor a measurable advantage. The inputs are synthetic. No
permissions are granted and no origin claims are made.
