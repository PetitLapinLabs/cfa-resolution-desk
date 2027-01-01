# Contractor offboarding evidence impact

Answer the question "what else was closed based on that evidence?"

`impact.py` performs a local, read-only simulation over synthetic records.
It uses Python 3.8+ and the standard library. No installation, network,
credentials, or external services are required.

## One withdrawn report, two different outcomes

```mermaid
flowchart TD
    R["Report v1 withdrawn"] --> A["Account disabled?"]
    R --> B["Access revoked?"]
    X["Separate current receipt"] --> B
    A --> C["Reopen account ticket"]
    B --> D["Keep access ticket closed"]
    classDef lost fill:#fee6cf,color:#522706,stroke:#c56020
    classDef kept fill:#cff3e7,color:#123d33,stroke:#23725f
    class A,C lost
    class B,D kept
```

**Why the split?** Both checks cited the report. Only one still has enough evidence without it. Withdraw the backup receipt too, and both tickets need review. The example concerns claims **about** access, never a command to restore access.

## Run

    python impact.py --demo
    python impact.py --export > fixture.json
    python impact.py --analyze fixture.json
    python impact.py --export | python impact.py --analyze -
    python -m unittest -v test_impact.py

`--demo` analyzes the built-in fixture. `--export` emits its complete input
JSON. `--analyze` reads UTF-8 JSON from a path or standard input (`-`).

Successful commands emit deterministic ASCII JSON to stdout. Invalid input
or an unreadable file gives exit code 2, a diagnostic on stderr, and no
stdout report. Analysis does not modify the input or change any decision.

## Exact input example

This is a complete, smaller two-tenant input. The exported fixture contains
additional controls and dependencies.

```json
{
  "schema": "cfa.impact.input/v1",
  "as_of": 100,
  "proofs": [
    {
      "tenant": "T1",
      "id": "report",
      "version": 1,
      "observed_at": 90,
      "max_age": 10,
      "valid": true
    },
    {
      "tenant": "T2",
      "id": "report",
      "version": 1,
      "observed_at": 90,
      "max_age": 10,
      "valid": true
    }
  ],
  "decisions": [
    {
      "tenant": "T1",
      "id": "D1",
      "owner": "offboarding",
      "obligation": "Disable account",
      "closed": true,
      "alternatives": [
        [{"kind": "proof", "id": "report", "version": 1}]
      ]
    },
    {
      "tenant": "T1",
      "id": "D3",
      "owner": "offboarding",
      "obligation": "Close account ticket",
      "closed": true,
      "alternatives": [
        [{"kind": "decision", "id": "D1"}]
      ]
    },
    {
      "tenant": "T2",
      "id": "D1",
      "owner": "offboarding",
      "obligation": "Disable account",
      "closed": true,
      "alternatives": [
        [{"kind": "proof", "id": "report", "version": 1}]
      ]
    }
  ],
  "invalidate": [
    {"tenant": "T1", "id": "report", "version": 1}
  ]
}
```

Expected results are T1/D1 REOPEN, T1/D3 REOPEN, and T2/D1 KEEP.

## Contract

- All object fields are exact. Unknown or missing fields are errors.
- Duplicate JSON object keys at any depth are errors.
- IDs, tenant, owner, and obligation are nonblank strings. Matching is
  case-sensitive, with no trimming or normalization.
- Integers exclude booleans and floating-point numbers. Versions are exact
  integers. All times use a common caller-defined integer unit.
- `max_age` is nonnegative. Future observations are rejected.
- `valid` and `closed` are JSON booleans.
- Proof keys are `(tenant, id, version)`. Decision keys are `(tenant, id)`.
  Each key must be unique in its respective collection.
- Every invalidation must identify an existing proof. Repeated
  invalidations have set semantics. An empty invalidation list is valid.
- References inherit the enclosing decision's tenant. Explicit tenant
  fields on references are rejected. Proof references require a version.
  Decision references forbid a version.
- Each decision has at least one alternative, and each alternative has
  at least one reference. References within an alternative are ANDed.
  Alternatives are ORed.
- Missing referenced keys are permitted and provide no support.
  An unknown invalidation target is an input error.

## Analysis

A proof is available before invalidation exactly when `valid` is true and

    observed_at <= as_of <= observed_at + max_age

The after-state removes the exact invalidated keys from this available set.

For each state, begin with available proofs and no supported decisions.
Repeatedly add decisions having at least one fully supported alternative.
Stop when no decision can be added. This computes the least fixed point.

An unanchored cycle cannot establish support. An independent alternative
can anchor a cycle. Removing its last anchor can withdraw support from
the entire cycle. The recorded `closed` flag determines reporting status
and is never treated as evidence.

Two reverse indexes map proof keys to direct consumers and decision keys
to dependents. Breadth-first traversal starts at invalidated proof keys
and follows all dependent decisions, including those with surviving
alternatives. A visited set terminates traversal through cycles.

## Report

The report schema is `cfa.impact.report/v1`. Its `decisions` array includes
all decisions sorted by tenant and ID for comparison across tenants.

| Prior state | Supported before | Supported after | Status |
| --- | --- | --- | --- |
| Open | Either | Either | OPEN |
| Closed | No | No | REVIEW |
| Closed | Yes | No | REOPEN |
| Closed | Yes | Yes | KEEP |

Removing evidence cannot create support.

Each row contains tenant, ID, owner, obligation, status, candidate,
reason, broken, and unavailable_before.

- `candidate` identifies reverse-reachable decisions, including preserved
  decisions and previously open decisions.
- `reason` is `previously_open`, `unsupported_before`, `support_lost`,
  or `support_remains`.
- `broken` lists direct references that lost support. A broken decision
  reference identifies a transitive dependency. Follow its row within
  the same tenant to trace the loss.
- `unavailable_before` lists direct references already unsupported,
  including missing, stale, invalid, and unanchored dependencies.

Reference lists are deduplicated and sorted. References inherit the row's
tenant. A KEEP row can have broken references when another alternative
survives. Reports omit raw proof records and alternative definitions.

## Built-in fixture

Both tenants have identical IDs and independent evidence. Only T1's
`report` version 1 is invalidated.

| Decision | Dependency | T1 | T2 |
| --- | --- | --- | --- |
| D1 | Report only | REOPEN | KEEP |
| D2 | Report OR independent proof | KEEP | KEEP |
| D3 | D1 | REOPEN | KEEP |
| D4 | D2 | KEEP | KEEP |
| D5 | Missing proof | REVIEW | REVIEW |
| D6 | D7 | REVIEW | REVIEW |
| D7 | D6 | REVIEW | REVIEW |
| D8 | Already stale proof | REVIEW | REVIEW |
| D9 | Report, previously open | OPEN | OPEN |

T1 candidates are D1, D2, D3, D4, and D9. T2 has no candidates.

The report being withdrawn is fresh at the inclusive age boundary before
invalidation. This models discovering that a previously accepted report
is unreliable. An already stale sole source cannot produce REOPEN under
the required before/after rule. D8 demonstrates that separate REVIEW case.

## Assumptions and limits

The caller supplies the evaluation time, tenant assignments, dependencies,
validity flags, and historical closure flags. The program does not verify
authenticity, signatures, provenance, external system state, or whether
offboarding actually occurred.

Support describes logical sufficiency under the supplied alternatives.
It does not establish which alternative a human historically relied on.
The report identifies possible exposure and simulated loss of support.

Input and indexes reside in memory. This is a synthetic experiment. There is no persistent storage, access enforcement or automatic remediation.

The supplied tests cover the CLI and analysis independently of any
external service. All eleven tests passed on Windows and Linux.
The Linux replay of the [input](impact-input.json) matched the [published report](impact-report.json).

## Where to draw the boundary

A supported decision means its *evidence formula* is satisfied, not that a reviewer has closed it. An open decision with adequate evidence can therefore support a dependent claim. Do not use that edge to mean a required approval was granted. Model an approval as its own current proof. A report includes every tenant in the supplied snapshot, so a trusted operator must isolate inputs and outputs before sharing.

For a real-world distinction, Microsoft documents that [revoking identity-provider access](https://learn.microsoft.com/en-us/entra/identity/users/users-revoke-access) does not by itself revoke every application session. A second copy of an identity-provider export is not a receipt from the application. This fixture uses no Microsoft data or APIs.


## Scaling the dependency check

The [first implementation](https://github.com/PetitLapinLabs/cfa-resolution-desk/blob/e0d896cea3e2adf72d12209a2e8ebaed7f50be35/handoff-lab/impact.py) made a full pass over the decision graph whenever it found another layer of support. A chain of 600 decisions took 600 such rounds to prove.

The new evaluator counts the distinct prerequisites left in each alternative. Each newly established fact goes onto a queue once. Only alternatives that reference it are notified. A decision becomes supported when **one** alternative reaches zero. This uses an extra in-memory index. The propagation step is linear in facts, alternatives and listed references under normal hash-table costs. The whole report is not: it still validates the batch and sorts output, and it rebuilds support twice per analysis.

### Measured, not extrapolated

Median wall time for one call to `impact.analyze`, milliseconds. Lower is better.

| Synthetic topology | Original | Worklist |
|---|---:|---:|
| 600 decisions in sequence | 240.132 | 6.964 |
| 600 sharing a single proof | 7.067 | 7.948 |
| 10,000 in sequence | not run | 178.970 |
| 10,000 sharing a single proof | not run | 145.335 |

The deep case improved by about **34×** here. The wide case at 600 did **not** show a gain. The spread of observations overlaps for that case. Treat this as a check of the failure mode, not a throughput guarantee. It excludes network, persistence, loading JSON, building the input and serializing results.

**Method.** Linux x86-64, CPython 3.12.16, `PYTHONHASHSEED=0`, one process, one warm-up and seven timed calls per shape and version. Alternate the version that runs first and collect garbage before each call outside the timer. Take `demo()`, keep proofs and invalidations, replace the decisions with copies of its first closed decision numbered from string `0`. For the chain, make each decision after 0 depend solely on the preceding one. For the wide case, keep all copies dependent solely on T1/report version 1. All decisions must be candidates for reopening and report REOPEN. Both implementations produced identical reports at 600. The two 10,000-decision cases were checked only on the new implementation.

<details>
<summary>Seven individual measurements per case, in ms</summary>

```text
600 chain
old 240.132 [283.038, 240.007, 240.132, 245.413, 239.244, 237.382, 262.512]
new 6.964 [13.21, 8.027, 7.735, 6.752, 6.964, 5.874, 6.544]
600 fanout
old 7.067 [4.674, 7.72, 7.766, 8.207, 4.399, 6.47, 7.067]
new 7.948 [3.935, 8.405, 7.965, 6.659, 7.948, 7.99, 6.899]
10000 chain
new 178.97 [173.721, 173.479, 182.69, 174.31, 238.789, 178.97, 179.154]
10000 fanout
new 145.335 [153.662, 144.534, 148.785, 145.335, 142.931, 143.708, 146.758]
```

</details>

### Reproduce the algorithm comparison

From `handoff-lab/` run:

```sh
python -B -m unittest -v test_impact
python -B -c "import test_impact; test_impact.benchmark_supported()"
```

The second command deliberately times only the **support kernel** before and after invalidation, not the end-to-end table above. The test module retains the slow reference for comparison. Its seeded 500 small graphs produce 1,000 before/after comparisons, including duplicate dependencies and cycles. No time cutoff is required to pass. The 10,000-decision tests cover both topologies.

**Next question:** can a persistent index update just the affected component without leaving a self-supporting cycle behind? This version deliberately recomputes the least fixed point, so a lost anchor cannot sustain its own dependents.
