# Count the sources, not the votes

**Two implementations agree on $80. The customer has only received $50.** The ledger omits a reversal. More calculations on that ledger cannot recover the missing fact.

Run the [four-case experiment](witnesses.py) from `handoff-lab/` on Python 3.11+ with SQLite. No credentials, model calls or installation.

```sh
python -B witnesses.py
python -B -m unittest -v test_witnesses
```

| Ledger, Python | Same ledger, SQL | Separate processor, SQL | CFA finding |
|---:|---:|---:|---|
| $80 | $80 | absent | REVIEW · one source |
| $80 | $80 | $50 | REVIEW · records contradict |
| $80 | $80 | $80 | CORROBORATED · amount matches the promise |
| $50 | $50 | $50 | CORROBORATED · **$30 still due** |

[Inspect the exact projections, timestamps and decisions](witness-report.json). All four cases run both implementations on synthetic single-stage inputs. The two source roles are assigned by the fixture. They are **not** two independently operated services. `CORROBORATED` describes the evidence, not permission to pay or close.

The strongest baseline here is a direct check of a current processor record. It also reveals the reversal. The second implementation does **not** recover information that is missing from both inputs. Its contribution is to cross-check the calculation. The comparison identifies when the records disagree instead of guessing which is true.

## Experiment design

Two separate questions drive this experiment.

1. Can an independent SQLite implementation reproduce the supported evidence
   facts and eligibility computed by the supplied recovery implementation?
2. Can agreement between implementations establish independent provenance?

The second answer is no. Two implementations can agree on the same incomplete
feed. Independent source identities must come from the owner.

## Reproduction

From `handoff-lab/` use Python 3.11+ with SQLite 3.25+ and the standard library. Keep `recovery.py` beside the two Python files.

```sh
python recovery.py --export > fixtures.json
python biodiversity.py --project fixtures.json
python recovery.py --export | python biodiversity.py --project -
python biodiversity.py --demo
python test_biodiversity.py
```

Use a UTF-8 preserving shell for redirected JSON. The test runner uses binary
subprocess input and temporary files directly.

Successful commands produce JSON on stdout. Invalid projection input produces
a JSON error on stderr and exit code 2. The test runner emits one JSON object
and exits 0 on success or 1 on failure.

The witness bridge and test runner import recovery; biodiversity.py does not. The projection uses a private in-memory
SQLite database per case, closed with contextlib.closing. There is no network
access, persistent financial storage, payment execution or authorization.

## Projection input

The input is UTF-8 JSON with exactly these fields at each object level.
Array elements below illustrate their complete schemas.

```json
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
      "id": "view",
      "as_of": 140,
      "snapshot": {"complete": true, "observed_at": 140},
      "processor_events": [{
        "tenant": "shop",
        "obligation_id": "order-1",
        "receipt_id": "r1",
        "revision": 1,
        "cents": 5000,
        "currency": "USD",
        "destination": "card-01",
        "status": "COMMITTED",
        "observed_at": 100
      }],
      "agent_claims": [{
        "id": "agent",
        "claim": "OPEN",
        "observed_at": 140
      }]
    }]
  }]
}
```

Validation rules:

- At most 4,000,000 input bytes. Duplicate JSON keys, floats and nonfinite
  numbers are rejected.
- 1..100 cases, 1..1000 stages per case, 0..10000 events and 0..10000
  claims per stage. At most 50000 cumulative receipt rows across all stages
  and cases.
- Unique case IDs and unique stage IDs within each case. Stage as_of values
  strictly increase. This deliberately rejects equal consecutive times,
  which the supplied primary accepts.
- Text is printable, trimmed and 1..128 characters. Currency is exactly
  three uppercase ASCII letters.
- Numbers are nonnegative integers excluding booleans. Money is at most
  1000000000000 cents. Promise cannot exceed charge. Revisions are at most
  9223372036854775807. Times and maximum age are at most 253402300799.
- Event status is PENDING, COMMITTED or REVERSED. Claim is OPEN or CLOSED.
  Claims are validated and have no financial effect.
- All observations are at or before their stage as_of. Snapshot complete is
  boolean. Its observed_at may be null only for an incomplete snapshot.
  Complete snapshots cover the maximum accepted evidence observation time.

## SQL semantics and output

Each stage adds validated events to its case's cumulative input. Foreign
tenant or obligation events are excluded. A window maximum in arrival order
identifies accepted revisions and equal-revision replays for the snapshot
coverage check. Lower revisions arriving after a higher revision are ignored.
An earlier accepted observation remains part of the coverage requirement.

A separate grouped maximum selects the highest revision for each tenant,
obligation and receipt. DISTINCT collapses repeated payloads regardless of
observation time. Payload identity comprises status, cents, currency and
destination. Multiple distinct payloads at the highest revision produce one
conflicted receipt.

Only unambiguous receipts matching currency and destination contribute.
Reversals contribute zero. Wrong-scope receipts and conflicts prevent proof.
Pending receipt count blocks eligibility even for zero cents.

Output has exactly these fields:

```text
schema = cfa.biodiversity.projection/v1
cases[] = {id, commitment, stages}
stages[] = {
  id, as_of, snapshot,
  confirmed_cents, pending_cents, pending_count,
  excess_cents, known_outstanding_cents,
  conflicts, wrong_scope, proof_ok, eligible
}
```

Commitment and snapshot retain the input schema. Counts and cents are
integers. Conflicts and wrong_scope are receipt counts. Proof and eligibility
are booleans.

Known outstanding is max(0, promise - confirmed). Excess is
max(0, confirmed - promise). Proof requires a complete snapshot within the
inclusive maximum age and no conflict or wrong scope. Eligibility additionally
requires exact confirmed promise and zero pending receipts.

Eligibility is a point-in-time evidence predicate. The SQL projection does
not enforce durable recovery policy, blocked-after-reopen behavior, history
of reopens, reviewer escalation or deadlines. It cannot authorize closure
or perform financial actions. Supported fixture agreement establishes no
general state-machine equivalence.

## Independent provenance

The Python API is corroborate(observations, commitment, now). Commitment is
the trusted validated owner commitment above. Now is the trusted evaluation
time. REQUIRED is fixed owner configuration containing ledger and processor.
Unknown source IDs are rejected.

Each observation has exactly these fields:

```text
source_id          printable identifier from REQUIRED
implementation_id  printable implementation identifier
scope              {tenant, obligation_id, currency, destination, promise_cents}
as_of              integer evaluation time
snapshot           {complete, observed_at}
projection         {
  confirmed_cents, pending_cents, pending_count, excess_cents,
  known_outstanding_cents, conflicts, wrong_scope, proof_ok, eligible
}
```

Projection values are supplied evidence facts from trusted adapters.
The first seven are nonnegative integers and the last two are booleans.
The function compares the supplied facts. It cannot independently establish
their underlying truth.

Scope must equal owner scope and as_of must equal now. Freshness uses the
snapshot observation time and owner maximum age. Same-source replicas must
agree on scope, time, snapshot and projection. Implementation IDs never
increase the source count. Different sources may have different fresh
snapshot timestamps.

The result contains verdict, reason, distinct_sources and fresh_sources.
Reason is an array of diagnostic strings. Distinct_sources counts declared
sources observed. Fresh_sources counts distinct sources passing scope,
evaluation time and snapshot freshness checks.

A missing source, stale or incomplete snapshot, scope or time mismatch,
same-source disagreement, fresh projection contradiction or failed proof
forces REVIEW. Two distinct required sources with fresh matching proven
facts yield CORROBORATED. Matching evidence can establish an outstanding
balance. Corroboration does not imply eligibility, payment or authorization.

Source IDs are trusted owner declarations. The experiment assumes the owner
correctly associates adapters with independent upstream sources. It provides
no identity authentication, anti-collusion protection, guarantee of source
independence or detection of two sources sharing hidden stale data.

## Counterexample and tests

For a lower-level comparison, `biodiversity.py --demo` returns observations and results for five scenarios. Unlike `witnesses.py`, that command uses one recorded comparator.

| Scenario | Expected evidence result |
| --- | --- |
| shared_old | REVIEW, one source reporting 8000 twice |
| reversal | REVIEW, independent processor reports 5000 |
| matching | CORROBORATED, two fresh matching sources |
| missing | REVIEW, missing processor |
| repeated | REVIEW, replicas still count once |

The shared old feed omits a revision-3 reversal while claiming a complete
snapshot at 140. SQLite projects 8000. The demo's second implementation
observation is a fixed synthetic recording. The test runner separately
executes actual recovery.analyze and SQLite on both feeds to verify agreement
at 8000 before disclosure and 5000 with the reversal.

The runner also compares all supplied fixture stages, executes all 120
orders of five events at 160, and executes all 24 orders without the
correction under both OPEN and CLOSED claims at 140. The latter 48 runs must
retain 3000 outstanding. Additional checks cover malformed inputs, scope,
conflicts, stale observations, replay coverage, zero-value pending receipts,
CLI paths and provenance disagreements.

The expected successful test summary includes ok=true, full_permutations=120,
missing_correction_permutations=24 and missing_claim_runs=48. The [test run](biodiversity-tests.json) passed on Windows and on Linux (Python 3.12.16, SQLite 3.55.0). The [demo output](biodiversity-report.json) matched across both runs. The 168 permutations and claim variations reuse one case; they are not 168 customers.

## What broke when we tested the assumption?

We passed outputs from the two real implementations into the source comparison at time 140. A complete-looking ledger omitted the $30 reversal. Both calculations were internally correct, both reported $80, and both were wrong about what happened.

| Evidence presented | Result | What it establishes |
|---|---|---|
| Python and SQL on the ledger | REVIEW · missing source | The arithmetic agrees. No independent confirmation. |
| 100 copies of the $80 observation, SQL on the same ledger, one $50 processor observation | REVIEW · contradiction | Copying an input cannot outvote a correction. |
| Both feeds now show $50 | CORROBORATED, not eligible | The two records agree that $30 remains due. |
| Mislabel the same incomplete feed as both sources | **CORROBORATED in error** | The owner must verify the collection paths. The program only knows the labels it receives. |

An implementation can be replaced; the standard of evidence stays with the owner. Never let an agent assign itself a new source identity. These examples compare amounts and evidence flags, not individual transaction identities across feeds. They cannot show that a bank posted a payment.

### Equal balances are a weaker claim than equal transactions

A second control keeps all scope and time fields unchanged, but replaces the two committed receipts ($50 + $30) on the processor side with two different receipt IDs worth $40 each. Both snapshots still sum to $80. The result is `CORROBORATED` **for the totals**. It does not mean the same transactions were found on both sides. In a system that needs receipt-level matching, require an owner-maintained correspondence between the records first. Without it, leave that question unresolved.
