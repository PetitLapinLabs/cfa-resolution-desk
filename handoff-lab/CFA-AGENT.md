# CFA Agent

[Resume an offline CFA-Agent review across processes](./RESUME.md)

[CFA Investigator](./INVESTIGATE.md) provides the existing strict MCP agent API. This directory adds two separate non-persistent Python 3.13 standard-library JSONL interfaces for dialogue and hypothesis admission. Neither is an MCP tool yet.

## Connect a model to the dialogue

Run `python -B cfa_dialogue.py --jsonl`. Send one bounded JSON object per line, using a distinct request ID for each turn.

```jsonl
{"case_id":"silent","request_id":"case1","intent":"CHECK"}
{"case_id":"silent","request_id":"case2","intent":"CHALLENGE"}
{"case_id":"silent","request_id":"case3","intent":"ASK"}
```

Use `CHECK` to inspect the evidence, `CHALLENGE` to question an inference, and `ASK` to prepare a specialist question about a specific unknown. `question_packet.issued` remains `false`. No second model is called automatically. Only the host can change the evidence revision. Exchange evidence and explicit questions without private reasoning.

## Inspect the offline replay

`python -B cfa_dialogue.py --export` emits synthetic replay data only. The live local interfaces are separate from this replay.

Render once from `console.template.html` with `python -B test_cfa_dialogue.py --render`. Do not overwrite an existing `CFA-Agent.html`.

Open `CFA-Agent.html` offline. Click **Show corrected evidence**, then **Prepare specialist question**, and inspect the JSON.

## Admit a model hypothesis

From PowerShell, print the fixed evidence packet.

```powershell
cd handoff-lab
python -B cfa_hypothesis.py --facts
```

The packet contains two public GitHub Actions run snapshots read through the GitHub API on January 2, 2027, from [Temporal](https://github.com/temporalio/sdk-python/actions/runs/52820066235) and [NVIDIA](https://github.com/NVIDIA-NeMo/DataDesigner/actions/runs/52758330196).

Give the packet to a model and request a single-line JSON proposal. For this example, Astra was invoked independently on Windows with the checked packet in its prompt. Its answer is `premise-check.jsonl`.

```powershell
Get-Content .\premise-check.jsonl | python -B cfa_hypothesis.py --jsonl
```

Omit `-Raw` to avoid extra blank records. Admission checks schema and references only. It performs no semantic validation and confers neither proof nor authority. The proposal was accepted as unconfirmed. A bogus run ID and `proven=true` were rejected.

## Why test the premise?

One same-head run went from 2 failed and 15 successful jobs to 17 successful jobs. Equal counts cannot establish repeated coverage. The other went from `action_required` with zero listed jobs to 49 successful jobs. An empty list cannot establish an earlier failure. Assume neither source independence nor causality.

Randomly compare asking reviewers to strike or support a premise against a searchable attempt comparison with equal review budgets. Score final notes blind against a preregistered rubric. Drop the idea if it yields as many or more unsupported notes per 100 reviews or adds more than two unnecessary holds per 100 approval-ready cases. No improvement has been measured.

## Run tests

```powershell
python -B -m unittest -v test_cfa_dialogue cfa_hypothesis
```

## Incident review and failed-job recovery

From `handoff-lab`, run this offline PowerShell example.

```powershell
@(
    '{"case_id":"silent","request_id":"s1","intent":"CHECK"}'
    '{"case_id":"silent","request_id":"s2","intent":"CHALLENGE"}'
    '{"case_id":"silent","request_id":"s3","intent":"ASK"}'
) | python -B cfa_dialogue.py --jsonl | ForEach-Object {
    $_ | ConvertFrom-Json | Select-Object intent,status,next_intent,review_state,charged,action_allowed
}
$packet = python -B cfa_hypothesis.py --facts | Out-String | ConvertFrom-Json
$packet.failed_job_recovery | ConvertTo-Json -Depth 5
$proposal = python -B cfa_hypothesis.py --demo | Out-String | ConvertFrom-Json
$proposal.hypothesis | ConvertTo-Json -Compress -Depth 5 | python -B cfa_hypothesis.py --jsonl
python -B -m unittest -v test_peer_contributions test_cfa_dialogue cfa_hypothesis
```

### Follow the review recommendation

Start with `CHECK`. Follow `next_intent` with a fresh request ID in the same process. Stop at `null`. A complete containment check can still require endpoint review. The recommendation takes at most three turns per unchanged revision.

| Review state | Next intent | Meaning |
|---|---|---|
| `ENDPOINT_REVIEW_REQUIRED` | `CHALLENGE` | A network block alone leaves endpoint resolution open. |
| `QUESTION_NEEDED` | `ASK` | Evidence is insufficient or conflicting. |
| `WAIT_FOR_HOST_EVIDENCE` | `null` | A question is prepared and unissued. Stop until the host supplies new evidence. |
| `REFER_OBSERVED_ACCESS` | `null` | Observed access warrants reviewer attention. |
| `REFER_ACTIVE_ENDPOINT` | `null` | The observed condition remains active. |
| `RESOLVED_IN_SCOPE` | `null` | Resolution covers only the observed condition. |

An optional `ASK` preserves a decisive review state. No question or referral is sent, no host work is scheduled, and `action_allowed` remains false. Existing request binding, replay, revision and charging rules still apply.

### Interpret the host calculation

`--facts` and admitted JSONL responses include `failed_job_recovery` keyed by the exact run ID string. Each entry has `rate` and `reason`. A numeric rate is the fraction of initially failed jobs with a successful matching outcome on attempt two. A null rate is unavailable and must never be counted as zero or 100 percent.

| Run | Rate | Reason |
|---|---|---|
| Temporal `52820066235` | `null` | `UNMATCHED_IDENTITIES` — two initial failures lack stable matching keys. |
| NVIDIA `52758330196` | `null` | `NO_INITIAL_FAILURES` — zero recorded failures leave no denominator. `action_required` is a run disposition. |

The Python helper `failed_job_recovery(run)` accepts trusted host data only. It assumes two attempts of the same run and head. A measurable run requires complete `jobs` lists in both split entries. Each job needs a unique, case-sensitive `stable_key` within its attempt and an `outcome` of `success`, `failed` or `other`. The host must independently establish identity across attempts. Names, positions, equal counts and green conclusions cannot establish it.

All tallies must be nonnegative exact integers consistent with the lists and run total. Every initial failure needs exactly one final success or failure. One success and one failure among two matched initial failures gives `0.5` with `MATCHED_IDENTITIES`. Invalid records or tallies yield `INVALID_EVIDENCE`, absent matches yield `UNMATCHED_IDENTITIES`, and an `other` outcome for a matched initial failure yields `NONFINAL_OUTCOMES`. These results carry a null rate.

The calculation measures listed job outcomes only. It cannot establish test equivalence or cause. Proposals cannot supply recovery data. Admission checks schema and references only, so even a false recovery claim can be echoed as an untrusted conjecture. Entailment remains unassessed, confirmation and authorization remain false.

### Run a bounded offline review

From `handoff-lab` in PowerShell, select one built-in synthetic case. Run `python -B cfa_dialogue.py --help` to list the choices.

```powershell
$json = python -B cfa_dialogue.py --review silent
if ($LASTEXITCODE -ne 0) { throw 'Review failed' }
$review = $json | ConvertFrom-Json
$review.trace | Format-Table intent, status, next_intent, review_state, charged, refs
$review | Select-Object review_state, total_charged, action_allowed, missing, unknown, does_not_imply | Format-List
if ($review.question_packet) { $review.question_packet | ConvertTo-Json -Depth 5 }
python -B -m unittest -v test_peer_contributions.ReviewCliTests
```

Each invocation starts a fresh local session with deterministic request IDs. It follows `next_intent` from `CHECK` until `null`, allowing at most three distinct turns. For `silent`, the complete containment check still leads to `CHALLENGE`, then `ASK` and `WAIT_FOR_HOST_EVIDENCE`. Stopping on `complete` can also miss an active endpoint referral.

`total_charged` sums the trace charges. References identify evidence without returning raw probes. Questions remain unissued, referrals stay local, and `action_allowed` is always false. A rejected turn, malformed response or invalid transition exits nonzero without printing a review summary.
