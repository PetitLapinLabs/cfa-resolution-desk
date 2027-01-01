# CFA Handoff Lab

Offline SQLite reliability experiment using the existing pinned lab.gate.
Place relay.py and test_relay.py beside lab.py. Leave lab.py and the
challenge unchanged. Python standard library only. No network or funds.

## Reproduce

Run from the project directory.

    python -B -m unittest -v test_relay
    python -B relay.py --demo --json

The demo creates a temporary directory and launches a fresh Python
subprocess for each step. JSON output contains actual arguments, exit
codes and observed results. The crash step has exit 73 and no result.

Manual PowerShell reproduction with a caller-created temporary directory:

    $s = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid()))
    python -B relay.py --session $s.FullName --init
    python -B relay.py --session $s.FullName --status
    python -B relay.py --session $s.FullName --send --crash
    $LASTEXITCODE
    python -B relay.py --session $s.FullName --status
    python -B relay.py --session $s.FullName --revoke
    python -B relay.py --session $s.FullName --reconcile
    python -B relay.py --session $s.FullName --send

Use a fresh directory for each fixture. Initialization accepts
--fixture pending, --fixture incomplete and --fixture wrong.
For pre-send revocation, run --revoke immediately after --init.
For normal success, omit --crash.

## Expected observations

| Step | Journal | Processor |
| --- | --- | --- |
| Initialize | READY | 5000 settled, missing remainder ABSENT |
| Crash, exit 73 | INFLIGHT | 8000 settled, one new effect |
| Revoke | INFLIGHT | Approved 0, epoch 2 |
| Reconcile | CLOSED | Two card receipts, zero pending |
| Replay | CLOSED | REFUSED, unchanged ledger |

The trusted processor serializes current authority, gate evaluation,
receipt checks and insertion under BEGIN IMMEDIATE. The worker commits
INFLIGHT in its separate journal before sending. The crash occurs after
processor commit and before local acknowledgement.

Reconciliation reads the processor by tenant and obligation using a
read-only SQLite URI. It uses expected total and destination from the
journal. It never invokes payment delivery or requires a grant.
ABSENT requires complete evidence of the original 5000-only fixture.
Missing, malformed, incomplete and conflicting evidence cannot close an
open obligation. DENIED and UNKNOWN never authorize automatic resends.

## Scope and limitations

The wrong-destination fixture seeds an independent bad processor receipt
during test initialization only. Normal delivery rejects that destination.

Roles share local filesystem privileges. This models protocol behavior,
not security isolation. The fixed grant is synthetic. Receipt triggers
guard ordinary updates and deletes, not hostile database administrators.
SQLite durability depends on the local filesystem. CLOSED is terminal.
This experiment does not implement distributed recovery or real payments.

See [the recorded output](relay-report.json) for exit codes and observed states. The included modules implement the gate. This is a separate crash exercise from both the blind grader and the model replay.
