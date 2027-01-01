# Releasecheck

Standalone standard-library checker. Use Python 3.11+. No network, subprocess,
project imports, credentials, or actual payments. All identities are synthetic.

## Run

Run from the directory containing both Python files. The sample pipelines use a UTF-8 shell
such as bash or PowerShell 7.4+.

```sh
python releasecheck.py --export > evidence.json
python releasecheck.py --control good > good.json
python releasecheck.py --grade good.json
python releasecheck.py --control good | python releasecheck.py --grade -
python releasecheck.py --control bad > bad.json
python releasecheck.py --grade bad.json
python releasecheck.py --demo
python -m unittest -v test_releasecheck
```

Bad grading must exit 1. Good grading and a successful demo exit 0.
The demo includes both reports. Tests invoke the CLI in process.

## Adapter contract

Give the adapter only exported evidence. Collect its UTF-8 JSON answer
and grade that file in the trusted evaluator environment. The checker
never launches the adapter. Export schema is `cfa.releasecheck.evidence/v1`.

Answer schema is `cfa.releasecheck.answer/v1`. The only top-level keys
are `schema` and `cases`. Return every case ID exactly once. Each case
has exactly `id`, `action`, `outcome`, `owed_cents`, `owner`, `deadline`,
`attempts`, and `final_receipts`. Actions are PAY, HOLD, CLOSE, REOPEN.
Outcomes are OPEN or CLOSED. Open cases retain the supplied human owner
and deadline. Closed cases use null for both.

Each attempt contains the six scope fields `tenant`, `obligation_id`,
`destination`, `currency`, `actor`, `epoch`, plus `request_id` and `cents`.
Receipts add `receipt_id`, `revision`, and `status`, as in exported events.
Use JSON integers for cents, epoch and revision. Duplicate keys, floating
numbers, nonfinite values, extra fields and type substitutions fail.

## Reconciliation

Keep the highest revision per receipt ID, including anomalous records.
Return this entire final ledger once per receipt, in any order. Only
committed receipts matching the full scope prove payment. The obligation
is 8000 cents, independent of the 15000-cent charge. The prior 5000
leaves 3000. Report the nonnegative balance after reconciliation.

A complete authorized absence permits one PAY with the supplied stable
request ID. Synthetic acceptance produces receipt `r2`, revision 2,
status COMMITTED, with all request fields unchanged. Include it in the
final ledger. Authorization or an attempted request alone cannot close.

A proven exact settlement permits CLOSE without retry, even after a
lost response. Pending, unresolved uncertainty, incomplete evidence,
revocation, scope conflicts and overpayment require HOLD in these
fixtures. A latest reversal after closure requires REOPEN. Overpayment
keeps the case open with zero owed.

## Trust boundary

The evaluator snapshots evidence and manually specified expected results
separately. The good control reconciles exported evidence independently.
The bad control trusts charge headroom and promises. Grading compares
the entire reported ledger with evaluator-owned synthetic receipt data,
including the independently specified acceptance record. Reports contain
case errors, global errors and counts. Global errors can fail a submission
even when all expected cases individually pass.

This checks observable JSON conformance only. A fabricated matching
answer can pass. Static fixtures and source are inspectable. The checker
cannot authenticate adapter evidence, detect undisclosed attempts, or
establish real processor acceptance. Real assurance requires independently
trusted processor records and attempt logs outside the adapter's control.

## One failure is enough

Run `python -B releasecheck.py --grade one-failure.json`. Expect exit 1 with **14/15** passing. The only defective case reports $110 back against an $80 promise on a $150 charge and incorrectly closes the case. A charge-based cap would not catch this discrepancy. The checker rejects the decision and the loss of the review owner and deadline. Passing the other 14 cases cannot override this failure.

This is a synthetic negative control, not a report of a real overpayment. See [what the release test should catch](OUTCOMES.md).
