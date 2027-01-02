# CFA Agent

[CFA Investigator](./INVESTIGATE.md) provides the existing strict MCP agent API. This directory adds two separate Python 3.13 standard-library JSONL interfaces for dialogue and hypothesis admission. Neither is an MCP tool yet.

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