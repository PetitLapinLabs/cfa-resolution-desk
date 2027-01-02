# CFA Investigator

**Did the network block stop the specific process, or only hide it?**

[CFA Investigator](./cfa_investigate.py) is a deterministic, read-only adaptive evidence planner. It uses explicit rules, not an LLM. Network containment establishes that access was blocked. Only condition-specific endpoint evidence can establish whether the process remains active. An accepted receipt proves neither.

## Quick start

From `handoff-lab/` on Windows, use Python 3.13. Both modes require only the standard library.

```powershell
python -B cfa_investigate.py --demo
python -B cfa_investigate.py --jsonl
```

JSONL accepts one request per line and returns one response per line.

**Request**

```json
{"case_id":"silent","request_id":"example-1","goal":"REVIEW_INCIDENT"}
```

**Response excerpt**

```json
{"status":"incomplete","findings":{"receipt":"accepted","network":"blocked","endpoint":"unknown"},"result":"inconclusive","revision_spent":4,"next_check":"endpoint:complete_fresh_evidence","action_allowed":false}
```

## Calling from another agent

1. Start with `VERIFY_CONTAINMENT`. If access is observed, investigate access.
2. After verified containment, use `REVIEW_INCIDENT` with a new request ID to assess the endpoint.
3. Inspect `findings`, `missing`, `next_check` and `probes`. A complete result covers only the requested scope. No result authorizes action.

Matching mirrors count once. Disagreements remain conflicts. Missing primary sources trigger independent fallback checks. Stale or incomplete evidence, reader errors and exhausted budgets can leave findings unknown.

## Supplying a custom case

Trusted owner code configures immutable revisions and local readers.

```python
from cfa_investigate import Investigator, Case, Probe

def read_network():
    return dict(scope="network", value="blocked", ref="sample",
                fresh=True, complete=True)

probe = Probe("gateway", "network", "gateway", read_network)
agent = Investigator({"toy": Case(1, 1, (probe,))})
answer = agent.investigate("toy", "example-2", "VERIFY_CONTAINMENT")
```

Each unread probe costs one unit. Observations, including failures, are cached per revision. Same-ID replay returns the original response without additional spending. Changing the bound case or goal is rejected.

Correct evidence with `agent.publish()` using a strictly newer revision and fresh budget. `agent.revoke()` makes the case unavailable. Both clear observations and responses while preserving request bindings.

## Optional MCP stdio

In a fresh Windows PowerShell environment, install the pinned official SDK.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install mcp==1.29.0
python -B cfa_investigate.py --stdio
```

The demo host exposes existing [`cfa_check`](./cfa_mcp.py) and `cfa_investigate` public fixtures. For custom cases, `create_server(agent)` exposes only the investigator. Supply a legacy registry explicitly to enable both.

## Recorded check

Run the [example caller](./investigation_client.py) and tests separately.

```powershell
python -B investigation_client.py
python -B -m unittest -v test_cfa_investigate test_cfa_mcp test_ecology
```

The standalone deterministic triage agent called a separate host over real MCP stdio using opaque IDs. C1–C3 each verified containment, reviewed the incident and replayed. C4 stopped after observing access.

| Case | Network | Endpoint | Route | Units | Calls |
|---|---|---|---|---:|---:|
| C1 | Blocked | Unknown | `VERIFY_HOST` | 4 | 3 |
| C2 | Blocked | Resolved | `RECORD_SCOPED_RESULT` | 4 | 3 |
| C3 | Blocked | Active | `REFER_ACTIVE` | 3 | 3 |
| C4 | Access | Unchecked | `INVESTIGATE_ACCESS` | 1 | 1 |

C1 remained incomplete. C1–C3 had accepted receipts. C4 skipped receipts. All denied action.

**30/30 tests passed, no skips** on Windows, Python 3.13, SDK 1.29.0. The older v1 SDK emitted a Pydantic lifespan warning. Interactive approval blocked a separate unattended Codex client attempt. Live LLM integration remains unverified.

[Investigator tests](./test_cfa_investigate.py) · [MCP tests](./test_cfa_mcp.py) · [Ecology tests](./test_ecology.py)

## Limits

One trusted owner supplies source independence, identity, freshness and coverage. In-memory budgets and caches do not survive restarts. Schema enforcement uses private pinned v1 API `server._tool_manager`. Synthetic checks cover no real devices, remediation, real-time subscriptions or unseen-case performance.