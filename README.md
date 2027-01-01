# CFA Ecology · v0.1.0-rc.1

**Source preview.** A read-only Python tool for asking whether evidence still supports an agent’s next step when a dependency disappears or approval changes. No installation, network or credentials required.

[Open the interactive lab](https://petitlapinlabs.github.io/cfa-resolution-desk/handoff-lab/ecology.html) · [Input format](https://github.com/PetitLapinLabs/cfa-resolution-desk/blob/6b60401fea15ae5f72e35a77795a25248d82707e/handoff-lab/ECOLOGY.md) · [Release policy](https://github.com/PetitLapinLabs/cfa-resolution-desk/blob/0a1c26d5e3efd1b9c1e1ae6d57fae0a9bbf9f8f1/handoff-lab/ecology/RELEASE-POLICY.md) · [Machine-readable gate results](checks.json)

From the extracted directory, with Python 3.11 or newer:

```sh
python -B -m unittest -v test_ecology
python -B topology_probe.py
python -B -m ecology --sweep 4 > campaign.json
python -B -m ecology --evaluate gate-inputs/candidate.json
python -B -m ecology --evaluate gate-inputs/broken.json
```

The final two commands replay **historical** inputs at their recorded clocks. Neither can authorize a new release. The evaluated package consists of the four files in `ecology/`, the test file and the probe. The README and JSON files are supporting release records.

## Why this candidate, not the previous build?

A fresh objection used to disappear when its source went offline. We kept the observations and the approval fixed and changed availability. The repaired evaluator holds the disputed case while allowing a separate, fully substantiated case to proceed.

| Gate input | Result |
|---|---|
| Previous implementation under the current tests | CONFLICT · 4 of 11 tests failed |
| Current code, one test host only | INSUFFICIENT_EVIDENCE |
| Current code, approval withdrawn | AUTHORITY_NOT_CURRENT |
| Pinned candidate on Windows and Linux | READY_FOR_HOST_RECHECK · 11 of 11 passed on each |

The live local MCP client used `cfa_check` with a case ID, not a model-generated assertion. The fixed host registry evaluated the observations. The operator checked the file hashes, controls, target and permission before publishing to this isolated preview channel. This is not a GitHub PR approval, automatic production deployment, or third-party certification.

**A meaningful failure remains.** When all sources present the same false result, the exercise can still be fooled. All 12 such negative controls failed among 228 synthetic classifications. Nothing here should execute a release, refund or access change without a separate current decision by the owner.

[Source under test](https://github.com/PetitLapinLabs/cfa-resolution-desk/tree/6b60401fea15ae5f72e35a77795a25248d82707e/handoff-lab) · [Review code](https://github.com/PetitLapinLabs/cfa-resolution-desk/blob/6b60401fea15ae5f72e35a77795a25248d82707e/handoff-lab/cfa_mcp.py) · [How the comparison works](https://github.com/PetitLapinLabs/cfa-resolution-desk/blob/6b60401fea15ae5f72e35a77795a25248d82707e/handoff-lab/ecology/RESULTS.md)

The two host runs used the same tests. They provide evidence of portability, not independent proof the design is right. The host assertions are not signed. The negative control used the older core with the current tests and examples; no other product source was changed. The advisory service itself is in the linked lab, not a dependency of this six-file core.
