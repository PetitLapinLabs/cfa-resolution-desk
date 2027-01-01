# Can a replacement do useful work?

No missing data is invented here. This experiment asks what an owner can still **justify** under a two-path rule when sources go offline. It does not estimate future reliability.

## 1. Change the available paths, not the truth

We took the normal case from each of 12 runs (three domains, four parameter variants). All supplied reports were fresh, correct and in scope. We tried every subset of the three upstream roots offline: eight combinations per run, **96 evaluations per policy**.

| Policy | Ready when a valid pair existed (48) | Stopped despite a valid pair (48) | Ready without enough support (48) |
|---|---:|---:|---:|
| Always use the same two independent sources | 24 | 24 | 0 |
| Count two channel labels | 48 | 0 | 12 |
| Choose any two disjoint paths | **48** | **0** | **0** |

The useful change is easiest to see when **B** fails. The fixed pair B+C stalls. A and C can still do the job. But if only A and its mirror remain, the two channel labels have the same dependency. Counting both is a mistake.

“Without enough support” does not mean the underlying statement was false in this experiment. It means the policy would have let the case through with only one root. We test wrong statements separately.

### Reproduce the comparison

1. From `handoff-lab/`, run `python -B -m ecology --sweep 4`. For each campaign use its manifest and the observations and context of the `normal` step.
2. Replace only `context.unavailable` with each subset of `[shared, independent_b, independent_c]`, including the empty set.
3. Compare `ecology.evaluate` with all observations, the same function keeping only the B and C channels, and `ecology.naive` with all observations. Count `action_ready` separately when at least two roots remain and when they do not.
4. This control deliberately uses correct evidence. Filtering observations to a preferred pair would be a poor way to handle actual objections. **Never filter out a contradiction to get a passing result.**

The 12 runs share a topology. They exercise different facts and dependency depths, not 12 independent businesses.

## 2. Change the design, not just the outage

The [three-root experiment](ROOT-LOSS.md) considers 343 different assignments of upstream dependencies to three sources. We recorded the [expected counts before execution](https://github.com/PetitLapinLabs/cfa-resolution-desk/blob/40c66317e6ee366368cf5457c81bad1bbc698a30/handoff-lab/ecology/ROOT-LOSS.md). We compared the evaluator with complete pair enumeration on every map, in both observation orders, intact and with each root removed separately. All 2,744 comparisons agreed.

**168** configurations had a usable pair when intact. **Only 6** still had one after the loss of *any* single root. The pattern that survived was one distinct root per source. A channel with more upstream dependencies can be *less* useful as a replacement.

This is exact for that toy universe. It is not a sample of industry deployments and 6/343 is not a field failure rate.

## 3. Repair a failure without moving the goalposts

The [original run](FAILURE-001.md) labelled a disputed amount as correct even in the outage case. We changed the hidden truth of that step to the lower amount, then **rescored the original decisions against the same revised truth** used for the repaired evaluator. We checked that all 228 inputs had identical observations, availability, clock and authority. Only the hidden scoring label and explanatory text changed for the disputed outage.

| Policy | Incorrect ready | Useful ready | Held when real condition true | Correct hold |
|---|---:|---:|---:|---:|
| Count channel labels, with objection fix | 36 | 60 | 84 | 48 |
| Original dependency evaluator, rescored | 24 | 60 | 84 | 60 |
| Repaired dependency evaluator | **12** | **60** | **84** | **72** |
| Never proceed | 0 | 0 | 144 | 84 |

All 12 changed classifications were the disputed outage. The 12 remaining false accepts were the **all sources wrong** controls. When the visible evidence is identical, an evaluator cannot distinguish a false claim from a correct one merely by counting paths. The 84 holds with true underlying state include missing, stale, conflicted or otherwise insufficient proof. They are not all mistakes.

### Check it yourself

Compare the [initial source](https://github.com/PetitLapinLabs/cfa-resolution-desk/tree/1feda6748a821121016054ecbd2eb9d6e16b9b50/handoff-lab) with this version. Run `python -B -m ecology --sweep 4` in each. Join on domain, variant and step ID. Compare the old and new `report.action_ready` against the **new** step's `truth_ready`. Do not compare their unadjusted aggregate totals. The [three regression inputs](FAILURE-001.md#reproduce-the-pair) isolate the change.

## 4. A run and its own job list are one origin

We checked [GitHub Pages run 53097752729](https://github.com/PetitLapinLabs/cfa-resolution-desk/actions/runs/53097752729), attempt 1, for this repository. It succeeded. Its build, deploy and report-build-status jobs (164423509153, 164423555214 and 164423555316) also succeeded. That gives us two ways to derive a green status but **not two independent tests**.

Run `python -B -m ecology --evaluate ecology/examples/github-run.json`. [The fixture](examples/github-run.json) uses the public workflow result and a projection of the three job results. The owner rule, grant, dependency graph and evaluation clock are illustrative. Both observations share the same run. Channel counting says READY; CFA returns REVIEW under the two-origin rule. This does not say the deployment failed.

GitHub distinguishes [a run ID from an attempt](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts). Retrying the same run does not create a new origin. This is an offline replay, not a live GitHub integration.
