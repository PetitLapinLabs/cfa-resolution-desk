# CFA · Software Biodiversity

**When one source fails, which decisions can still be trusted?**

Consider three reports on a deployment. Two are copies of one test result. The third is an independent build. Shut down the system behind the first two, and two of your three lights go dark at once. A fourth check only helps if it can still run and supply the missing evidence.

CFA Ecology is a small Python library and command-line lab for testing that question before anyone depends on the answer. It is part of the CFA project, alongside [recovery](../RECOVERY.md), [decision impact](../IMPACT.md) and [two-implementation comparisons](../BIODIVERSITY.md).

**[Open the live failure lab](https://petitlapinlabs.github.io/cfa-resolution-desk/handoff-lab/ecology.html)** · [Read the charter](CHARTER.md) · [Compare designs](RESULTS.md) · [Break it yourself](FAILURE-001.md) · [Input and Python API](../ECOLOGY.md)

In the browser, try **Lose shared root → Cascade once → Repair → Revoke grant**. The first loss leaves two valid sources. The next removes one too many. Access can be revoked independently of the evidence. These are recorded evaluations, not a live deployment.

**[Download the read-only source preview](https://github.com/PetitLapinLabs/cfa-resolution-desk/archive/107502c56e15efd9d751d52ded29a8d8de6c8361.zip)** · [Release evidence](https://github.com/PetitLapinLabs/cfa-resolution-desk/blob/107502c56e15efd9d751d52ded29a8d8de6c8361/checks.json) · [Try the review-once agent exercise](REVIEW-ONCE.md) · [Replay three histories for one ticket](review-replay/README.md)

## Ask from an agent

Use the [read-only MCP tool](../MCP-ADVISORY.md) to look up an owner-prepared snapshot by case ID. An agent cannot turn a proposed action into authority. For a release, two green views of the same GitHub run count as one origin. [See the workflow replay and the cost study](ECONOMICS.md).

## Start with one broken case

Run from `handoff-lab/` with Python 3.11+. No package install, paid provider, account or network access is needed.

```sh
python -B -m ecology --evaluate ecology/examples/blocked_contradiction.json
python -B -m ecology --evaluate ecology/examples/shared_outage.json
```

The first case should return **REVIEW**. A source raised an objection before it went offline. The second should return **READY**. It has the same outage, no contrary observation and two usable routes. Neither result takes an action.

## A fourth job without changing the engine

A depot expects 24 cartons for P-204. The warehouse display and dashboard rely on the same system. A carrier record and a supervisor's separately recorded count are still available.

```sh
python -B -m ecology --evaluate ecology/examples/shipment.json
```

Try these changes to a **copy** of [shipment.json](examples/shipment.json). No software edits or named vendors are needed. Replace `context.unavailable` for each row.

| Unavailable | What remains | Advisory result |
|---|---|---|
| `["warehouse-system"]` | Carrier and manual count | READY |
| `["carrier-system","paper-tally"]` | Two screens reading one warehouse system | REVIEW |
| `["warehouse-system","carrier-system"]` | Manual count only | REVIEW |

Restore the first row and change `manifest.authority.granted` to `false`. The two observations still agree; the proposal is no longer current. The check must return REVIEW. This fourth example is synthetic and separate from the scored campaigns.

## Try a different job

1. Define the facts that must be true. A refund needs the right amount **and** destination. Offboarding needs access disabled **and** an inactive account. A release needs the intended build **and** a passing result.
2. Map channels to their real sources and list upstream dependencies. Keep that map and the current authority outside the worker. Multiple names for one source must lead back to the same origin.
3. Supply the observations with their revisions and timestamps. Mark a dependency unavailable. Run the same case again. Inspect which paths were selected or blocked and why.
4. Rotate the owner’s authority epoch without updating the worker’s proposal. Evidence may still be sufficient, but the proposal should no longer be eligible.

The CLI accepts one combined JSON file for reproducibility. A host using the [Python API](../ECOLOGY.md#python-api) must bind the manifest and channel identities itself. Giving an untrusted worker control of the whole envelope defeats the experiment.

## Run the full experiment

```sh
python -B -m unittest -v test_ecology
python -B -m ecology --sweep 4 > campaign.json
```

The sweep includes refunds, contractor offboarding and software releases. Each policy sees the same inputs. The harness knows the synthetic ground truth, but the policies do not. A useful policy must avoid unsupported decisions **without needlessly shutting down**.

[Replay two green views of a real GitHub run](RESULTS.md#4-a-run-and-its-own-job-list-are-one-origin). They are not two independent tests.

## Limits

Read-only, deterministic and local. This version tests declared dependency relationships, not whether two real providers actually operate independently. No persistence, authentication or operational enforcement. A common falsehood can still fool all available sources. A worker cannot use a READY verdict as a payment instruction, access change or release approval.
