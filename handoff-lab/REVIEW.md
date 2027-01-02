# Offline CFA review

MIT licensed. Requires Python 3.13 and its standard library. Keep `cfa_review.py` beside `cfa_resume.py`, `cfa_dialogue.py`, `cfa_investigate.py` and the supplied tests.

The reviewer follows a synthetic incident from a containment check to a terminal assessment. A completed network check can leave the endpoint condition unresolved. Every output has `action_allowed` set to `false`.

## Windows walkthrough

Run these commands in PowerShell from the directory containing the modules. Keep the same PowerShell session throughout the walkthrough.

### 1. Create an isolated incident

    $dir = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $dir | Out-Null
    $db = Join-Path $dir "demo.db"
    python -B -S -c "import sys, cfa_resume as h; h.initialize(sys.argv[1], 'incident', 'silent')" "$db"

Each run creates a unique directory containing its own `demo.db`. Initialization creates revision 1 with the `silent` fixture and refuses to overwrite an existing file.

### 2. Before review — stop at the first complete response

Send one CHECK through the persistent host CLI using a separate demonstration request ID.

    '{"case_id":"incident","request_id":"naive-check","intent":"CHECK"}' | python -B -S cfa_resume.py --db "$db"

Expect the following fields in the JSON response.

| Field | Expected value |
|---|---|
| `status` | `complete` |
| `result` | `contained` |
| `findings.network` | `blocked` |
| `findings.endpoint` | `not_checked` |
| `review_state` | `ENDPOINT_REVIEW_REQUIRED` |
| `next_intent` | `CHALLENGE` |

A consumer that stops at `complete` misses the endpoint review. The observed network block supports containment within the checked scope. Endpoint resolution remains untested.

### 3. After review — follow the evidence

    python -B -S cfa_review.py --db "$db" --case-id incident

Expect `status` to be `reviewed` and the trace to contain three turns.

| Intent | Status | Review state |
|---|---|---|
| CHECK | `complete` | `ENDPOINT_REVIEW_REQUIRED` |
| CHALLENGE | `incomplete` | `QUESTION_NEEDED` |
| ASK | `question` | `WAIT_FOR_HOST_EVIDENCE` |

The final assessment should report the observed network block under `supported` and insufficient endpoint coverage under `unknown`. Look for `endpoint:complete_fresh_evidence` in `missing`.

The endpoint question requests fresh, independent per-host evidence. Its `issued` field is `false`. The packet contains no verified endpoint references. The overall assessment retains `gateway-1` and `controller-1`, which describe network and controller evidence.

The earlier demonstration CHECK already paid for the network observation. Expect three fresh review turns and `total_charged` of 3 for this invocation. A fresh request can reuse an observation at zero cost.

### 4. Repeat the command in a fresh process

    python -B -S cfa_review.py --db "$db" --case-id incident

Expect the same assessment and question packet, with `replay_turns` of 3, `fresh_turns` of 0 and `total_charged` of 0. The host replays committed requests using their stable IDs.

### 5. Publish a correction and review again

Only the trusted host publishes revisions.

    python -B -S -c "import sys, cfa_resume as h; h.publish(sys.argv[1], 'verified', 2)" "$db"
    python -B -S cfa_review.py --db "$db" --case-id incident

Expect revision 2, a CHECK followed by CHALLENGE, and `RESOLVED_IN_SCOPE`. The assessment should include the observed network block and resolution of the observed endpoint condition. There should be no question packet. Overall safety remains unknown.

The previous revision's endpoint gap no longer appears in the assessment. The replacement fixture supplies fresh evidence for the new revision.

## Run the tests

Run the reviewer, consistency and persistent host suites explicitly.

    python -B -S -m unittest -v test_cfa_review test_review_consistency test_cfa_resume

To discover all test modules in the directory, run:

    python -B -S -m unittest discover -v -s . -p "test*.py"

For a focused consistency regression check, run:

    python -B -S -m unittest -v test_review_consistency

The supplied reviewer tests launch the actual `cfa_review.py` CLI in separate Python processes. They also exercise the callable interface for failures and publication between turns. The consistency suite injects malformed and contradictory public replies through that interface.

Check for these expected outcomes.

- All built-in fixtures agree with the local dialogue baseline on terminal assessments.
- Lost committed replies can be recovered by rerunning the CLI. Replayed requests incur no further charge.
- Missing request IDs, invented statuses and results inconsistent with findings produce a claim-free `hold`.
- Incompatible network observations across CHECK and CHALLENGE produce a `hold` at the same revision.
- An unresolved endpoint cannot become resolved between CHALLENGE and ASK at the same revision.
- A jump from revision 1 to revision 5 permits a new CHECK and a clean assessment of revision 5.
- Revocation, refusal and revision regression produce a `hold`. Repeated revision changes stop after six attempted calls.

## Client contract

For direct use, call `cfa_review.review(cfa_resume.Agent(path).turn, "incident")`.

Reserve `review-CHECK`, `review-CHALLENGE` and `review-ASK` for this consumer in each incident. Restart the entire command after a lost response. The client uses the public turn interface and keeps no separate persistent journal.

Each accepted reply must echo the requested case, request ID, intent and goal. The reviewer checks revision and accounting fields, derives the expected investigation result from the assessed scopes, and checks the corresponding status. ASK must preserve that result in `investigation_result` and provide the expected unissued packet.

Within one revision, shared scopes must retain consistent findings, probe identities, roots, observation states, references and evidence gaps. CHECK assesses only the network. An incident review may add endpoint and receipt evidence. Probe order, reuse flags and charges can differ without changing the observations.

A newer revision clears the previous evidence and trace. If it arrives during a follow-up, the reviewer restarts at CHECK and checks subsequent replies against evidence already observed at the new revision.

| Output | Meaning |
|---|---|
| `reviewed` | A validated terminal route, including referral or waiting for evidence |
| `hold` with `invalid_or_unavailable` | A rejected, malformed, inconsistent, regressing or unavailable turn |
| `hold` with `turn_limit` | Six attempted calls without an accepted terminal assessment |

A hold carries only status, reason, the action flag and counters. It contains no assessment, evidence references, trace or question packet. Inspect the JSON status even when the process exits successfully.

`turns` counts attempted calls. Fresh and replay counts and `total_charged` cover validated responses observed during this invocation, including accepted work discarded on a revision change. Lost replies and earlier invocations are excluded. These counters cannot reconstruct lifetime expenditure.

## Trust boundaries

This offline demonstration assumes an intact trusted incident database, unchanged synthetic fixtures and dialogue implementation, synchronous host replies and sufficient journal capacity.

The client checks consistency of public responses. It cannot authenticate the host, establish independent source provenance, detect rollback across processes or guarantee freshness after the final turn. The review has no atomic multi-turn snapshot, live security capability, external question delivery or action authority.
