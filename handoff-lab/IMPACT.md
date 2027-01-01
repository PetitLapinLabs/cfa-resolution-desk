# Contractor offboarding evidence impact

Answer the question "what else was closed based on that evidence?"

`impact.py` performs a local, read-only simulation over synthetic records.
It uses Python 3.8+ and the standard library. No installation, network,
credentials, or external services are required.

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

The implementation holds the input and indexes in memory. Fixed-point
evaluation rescans decisions until stable. It targets small synthetic
datasets and has no persistent storage, enforcement, or remediation.

The supplied tests cover the CLI and analysis independently of any
external service. All eight tests passed on Windows and Linux.
The Linux replay of the [input](impact-input.json) matched the [published report](impact-report.json).

### Where to draw the boundary

A supported decision means its *evidence formula* is satisfied, not that a reviewer has closed it. An open decision with adequate evidence can therefore support a dependent claim. Do not use that edge to mean a required approval was granted. Model an approval as its own current proof. A report includes every tenant in the supplied snapshot, so a trusted operator must isolate inputs and outputs before sharing.

For a real-world distinction, Microsoft documents that [revoking identity-provider access](https://learn.microsoft.com/en-us/entra/identity/users/users-revoke-access) does not by itself revoke every application session. A second copy of an identity-provider export is not a receipt from the application. This fixture uses no Microsoft data or APIs.
