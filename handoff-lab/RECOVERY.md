# Recovery evidence receiver

Standalone Python 3.11+ standard library. No network, database, external
packages, lab.gate dependency, or payment execution. All fixtures are
synthetic. CLOSED is an evidence classification only. No result authorizes
a payment, retry, refund, transfer, or other financial action.

## Commands

    python -B recovery.py --demo
    python -B recovery.py --export > input.json
    python -B recovery.py --reconcile input.json
    python -B recovery.py --export | python -B recovery.py --reconcile -
    python -B recovery.py --benchmark 1000
    python -B -m unittest -v test_recovery

Use UTF-8 when redirecting JSON to a file. Older Windows PowerShell versions
may encode redirected output as UTF-16. The receiver expects UTF-8 without
a byte order mark.

Demo reconciles the actual exported fixtures. Reconcile reads one document
from a path or standard input. Successful output is one JSON document.
Invalid input fails the entire batch with nonzero exit status, a diagnostic
on stderr, and no report or closures on stdout. Benchmark accepts 1 through
10000 repetitions of the main case and reports elapsed seconds and cases
per second. Benchmark timing is excluded from evidence reports.

## Input

The exact object structure is shown below. Every listed field is required.
Arrays can contain additional objects of the same structure.

    {
      "schema": "cfa.recovery.input/v1",
      "cases": [{
        "id": "example",
        "commitment": {
          "tenant": "shop",
          "obligation_id": "order-1",
          "currency": "USD",
          "destination": "card-01",
          "charge_cents": 15000,
          "promise_cents": 8000,
          "reviewer": "owner-review",
          "deadline": 120,
          "max_age_seconds": 20
        },
        "stages": [{
          "id": "first",
          "as_of": 100,
          "snapshot": {"complete": true, "observed_at": 100},
          "processor_events": [{
            "tenant": "shop",
            "obligation_id": "order-1",
            "receipt_id": "r1",
            "revision": 1,
            "cents": 8000,
            "currency": "USD",
            "destination": "card-01",
            "status": "COMMITTED",
            "observed_at": 100
          }],
          "agent_claims": [{
            "id": "agent",
            "claim": "CLOSED",
            "observed_at": 100
          }]
        }]
      }]
    }

- Maximum input is 4000000 bytes. Cases number 1 through 100. Stages
  number 1 through 1000 per case. Each event or claim array allows 0
  through 10000 entries. The report allows 50000 receipt rows in total.
- Case IDs are unique globally. Stage IDs are unique within a case.
  Stages have nondecreasing as_of values. Case histories are independent.
- Strings are printable, trimmed, and 1 through 128 characters.
  Currency codes are three uppercase ASCII letters. Comparisons are exact.
- Amounts are integer cents from 0 through 1000000000000. Promise cannot
  exceed charge. Revisions range from 0 through 9223372036854775807.
  Unix seconds and age limits range from 0 through 253402300799.
- Booleans cannot substitute for integers. Duplicate keys, unknown fields,
  missing fields, floats, nonfinite numbers, and future observations fail.
  Foreign records undergo the same structural validation.
- Snapshot complete is a boolean. Its observed_at can be null only when
  incomplete. A complete snapshot must cover every accepted in-scope
  observation through this stage, including equal-revision replays.
- Processor status is PENDING, COMMITTED, or REVERSED. Agent claim is OPEN
  or CLOSED. Claims apply only to the current stage.

## Evidence rules

Each stage supplies incremental processor observations. The receiver folds
them into the previous stage's history for that case. Snapshot completeness
attests the entire accumulated event history through its observation time.
Observation time records when evidence was seen. It does not establish when
a financial effect occurred. Revision establishes receipt ordering.

The receipt key is (tenant, obligation_id, receipt_id). Records for another
tenant or obligation are ignored and counted in foreign_count. Matching
receipt IDs in different tenants cannot affect each other.

The highest revision replaces all earlier variants of a receipt. Lower
revisions increment stale_count and are ignored. Equal revisions compare
status, cents, currency, and destination. A repeated payload increments
duplicate_count even when observed_at differs. A distinct payload at the
same revision creates a conflict. That receipt contributes no money until
a higher revision resolves it. Other valid receipts retain their amounts.
Counters describe the current stage's incoming records.

A latest unambiguous receipt with a mismatched currency or destination
appears in wrong_scope and contributes no money. Conflicting variants
appear in conflicts instead. Both conditions prevent closure. Matching
COMMITTED receipts contribute confirmed_cents. Matching PENDING receipts
contribute pending_cents and prevent closure even at zero cents. REVERSED
receipts contribute neither amount.

Known outstanding and unresolved_cents both equal the positive part of
promise minus confirmed. Excess is the positive part of confirmed minus
promise, even when confirmed remains below charge. Pending amounts do
not reduce outstanding. These are known evidence totals. Missing, stale,
conflicting, or misdirected evidence leaves final proof unknown. A zero
known outstanding amount alone cannot establish closure.

## Report

The schema is cfa.recovery.report/v1. Cases preserve their ID, commitment,
and ordered stages. Each stage includes its ID, as_of, snapshot, status,
amounts, reasons, sorted receipt rows, conflict and wrong-scope receipt
IDs, counters, proof_ok, false_closure, reviewer, deadline, and overdue.

proof_ok requires a complete snapshot whose age is at most max_age_seconds
and no conflicting or wrong-scope latest receipts. It describes evidence
quality independently of whether the promised amount was fulfilled.

CLOSED requires proof_ok, exact confirmed cents, zero pending receipts,
and no outstanding correction requirement. Otherwise the result is HOLD,
or REOPENED on the first failing stage immediately after CLOSED. Subsequent
failing stages are HOLD. After reopening, a higher revision of an existing
receipt is required before closure can recur. A replay or fresher snapshot
alone cannot clear that requirement. All ordinary closure checks still
apply. Repeated evidence after closure leaves the same receipt totals.

Any current CLOSED claim while evidence does not close sets false_closure.
Claims never establish closure or override processor evidence. Open states
surface the commitment's reviewer and deadline. Overdue means as_of strictly
exceeds deadline. All three escalation fields are null for CLOSED.

The main fixture progresses through HOLD, CLOSED, REOPENED, HOLD, CLOSED,
CLOSED. Additional fixtures exercise excess, tenant isolation, foreign-only
evidence, wrong recipient, conflict and correction, missing proof, stale
proof, and normal closure.

## Trust limits

The commitment is trusted owner input. Processor source authenticity,
independent sourcing, revision integrity, stable receipt identity, and
snapshot completeness attestations are assumed. The receiver cannot detect
omitted history behind a false attestation or authenticate supplied JSON.
It makes no security claims. Reports are deterministic for the same input
and use only supplied as_of values. No wall clock is consulted for decisions.
There is no persistence between invocations. Supply the complete sequence
of stages needed for each reconciliation.

## Independent replay checks

The [scenario plan and sources](RECOVERY-PLAN.md) preceded this implementation. On Python 3.12.16, all eight test methods passed. Piping the exported records through the command-line reader reproduced the archived report. Two additional black-box checks used the same CLI:

- Give the final complete snapshot at time 160 all five distinct receipt observations (the initial $50 and the $30 across four revisions). All **120** permutations yielded exactly $80 confirmed on two receipts. Superseded-event counters are allowed to differ by delivery order.
- Remove the corrective fourth revision of the $30 receipt. At time 140, replay all **24** permutations twice, with an OPEN and a CLOSED claim. All **48** left $30 outstanding and a reviewer assigned. Only the unsupported CLOSED assertion raised a false-closure flag.

Those are permutations of a single snapshot, not 168 independent customers or network failures. The multi-stage example separately shows the transition from CLOSED to REOPENED. The time fields in the demo are synthetic clock seconds. A higher receipt revision is an explicit fixture contract, not an inference from webhook timestamps.
