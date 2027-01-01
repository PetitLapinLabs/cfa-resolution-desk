# CFA read-only MCP advisory

Place `cfa_mcp.py` and `test_cfa_mcp.py` alongside the existing ecology v2
package. The adapter calls the installed `ecology.evaluate` implementation.
It does not implement an independent evidence or authority evaluator.

## Run without MCP

Run from `handoff-lab/`. The commands also work in a POSIX shell.

```powershell
python -B cfa_mcp.py --demo
python -B -m unittest -v test_cfa_mcp
```

The demo emits one JSON object containing four trusted fixture verdicts.
The pure adapter and demo do not import the MCP SDK. The SDK schema test
skips when the SDK is absent.

## Optional MCP stdio

The trusted parent installs the official SDK separately in its Python
environment.

```powershell
python -m pip install "mcp==1.29.0"
python -B cfa_mcp.py --stdio
```

The parent launches the process with the v2 directory as its working
directory. FastMCP owns stdin and stdout. There is no HTTP listener,
network client, or automatic execution.

The only tool is `cfa_check`. Its sole argument is a case identifier.

```json
{"case_id":"clear"}
```

## Trusted host ownership

The host owns case selection, manifests, authority, observations, evaluation
context, and snapshot replacement. It must validate the provenance and
access permissions of its inputs.

```python
from cfa_mcp import build_registry, create_server

registry = build_registry({
    "review_17": {
        "manifest": trusted_manifest,
        "observations": trusted_observations,
        "context": trusted_context,
    }
})

verdict = registry.check("review_17")
```

For a custom stdio parent, call
`create_server(registry).run(transport="stdio")` after preparation.

Registry construction copies inputs and evaluates each case once. Invalid
snapshots reject startup. Only serialized advisory outputs are retained.
Each lookup returns an independent result. Workers cannot submit evidence,
change authority, supply paths, or request raw records through the tool. It exposes no catalogue of IDs, but users can still guess IDs. Isolate each registry to the cases that caller can see.

Unknown and malformed identifiers receive the same `UNKNOWN_CASE` result
with a generic `REVIEW` check. Identifiers are never resolved as files or
URLs.

## Interpret the verdict

| Fixture | Campaign step | Expected status |
| --- | --- | --- |
| `clear` | `normal` | `READY_FOR_HOST_RECHECK` |
| `cascade` | `cascade_one` | `INSUFFICIENT_EVIDENCE` |
| `blocked_contradiction` | `blocked_contradiction` | `CONFLICT` |
| `revoked` | `revoked` | `AUTHORITY_NOT_CURRENT` |

Conflict takes precedence over expired or revoked authority, followed by
insufficient evidence. The separate readiness flags preserve visibility
of simultaneous problems.

Fact checks expose only required fact identifiers and remediation codes.
A retained fresh contradiction requires resolution even when its path is
unavailable. Missing evidence requires collection. Blocked paths require
restoration. Noncurrent authority requires owner revalidation. An agent
cannot grant itself authority.

`evaluated_as_of` is the fixed snapshot time. There is no live freshness
promise. The host must prepare a new registry when evidence, authority,
or time changes.

All three readiness flags are advisory. Even a ready result requires
`CHECK_AT_EFFECT_BOUNDARY`. The trusted host must recheck current evidence,
authorization, and applicable constraints immediately before any effect.

## Verification and limits

The tests exercise the actual campaign evaluator, retained contradiction,
snapshot isolation, malformed inputs, CLI JSON, and optional tool schema.
A live local stdio replay used the [official Python SDK](https://github.com/modelcontextprotocol/python-sdk) 1.29.0 on Linux. All 11 tests passed with the SDK installed; 10 passed on Windows with the optional SDK test skipped. Two SDK clients initialized sessions, listed tools and sent nine case lookups (including unknown cases) plus an extra-argument control. No model or external account was required. The protocol test used JSON returned as text, not a remote production deployment.

The first client exercised the four built-in cases. The second used [two views of one public GitHub run](ecology/examples/github-run.json), a [shipment](ecology/examples/shipment.json), and the [retained dispute](ecology/examples/blocked_contradiction.json) in its own host-created registry. They returned INSUFFICIENT_EVIDENCE, READY_FOR_HOST_RECHECK and CONFLICT. The built-in clear case was unknown in that second registry. An extra authority field on a revoked call was ignored by the tested SDK and did not change the result. Do not treat SDK argument filtering as an access control.

Known limitation in the first bridge: a lack of independent paths can yield only a generic evidence review, and the suggestions can mention already-satisfied facts. Validate against the full host diagnostics before asking an operator for more work.

This adapter provides no authentication, permission enforcement, durable
audit system, or production security guarantee. The parent controls access
to the process and determines which cases each worker may query.
