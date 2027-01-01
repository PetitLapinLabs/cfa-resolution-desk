# Failure 001 · An outage is not a retraction

With the same set of observations, the same time and the same authority, changing only the availability of the shared dependency made the original evaluator switch from REVIEW to READY. In the refund example the ledger reported $125 at revision 1 and a subsequent entry reported $124 at revision 2.

Run `python -B -m ecology --demo` from the parent directory. Compare the first campaign's `contradiction` and `blocked_contradiction` steps. In the first design, `_evaluate` skipped a source as soon as any ancestor became unavailable. That protected against counting its support, **but also discarded the contradiction**. If the lower amount is the truth, this is a false acceptance. The original fixture happened to count the higher amount as true, so all nine tests passed.

**Expected repair:** Losing a route removes its ability to support a claim. It does not cancel a fresh objection already received. Keep that objection visible until superseded or expired under the stated contract. Still allow the ordinary shared outage when two other disjoint sources agree and no objection exists.

The experiment is a batch replay. A caller that withholds history can still hide an objection. A durable receiver has to retain it outside the worker.

## Reproduce the pair

The [original evaluator](https://github.com/PetitLapinLabs/cfa-resolution-desk/tree/1feda6748a821121016054ecbd2eb9d6e16b9b50/handoff-lab) was retained for comparison. From `handoff-lab/`, run:

```sh
python -B -m ecology --evaluate ecology/examples/contradiction.json
python -B -m ecology --evaluate ecology/examples/blocked_contradiction.json
python -B -m ecology --evaluate ecology/examples/shared_outage.json
```

- [Before the outage](examples/contradiction.json): REVIEW.
- [After the outage](examples/blocked_contradiction.json): the defective version reported READY. **Only `context.unavailable` changed.** The expected result is REVIEW.
- [Same outage without the objection](examples/shared_outage.json): READY. A blanket outage stop would break this control.

## After the repair

An unavailable path can no longer provide positive support. Its fresh contradictions and conflicting same-revision values still count. Newer evidence or expiry can clear the objection under the input contract. Restoring the source is not sufficient on its own.

The fixed CLI returned **REVIEW / REVIEW / READY** on the three inputs, by filename and stdin. All 12 blocked-objection cases now held; all 12 ordinary single shared outages still proceeded. The rest of the outcomes are in [the matched replay](RESULTS.md).

## Before the repair

Four variants across refunds, contractor offboarding and software release. Each has 19 steps. The 228 synthetic classifications below are correlated, not field rates.

| Policy | Incorrect ready | Useful ready | Held despite true outcome | Correct hold |
|---|---:|---:|---:|---:|
| Count channel labels | 36 | 72 | 84 | 36 |
| Check dependency paths | 12 | 72 | 84 | 60 |
| Hold everything | 0 | 0 | 156 | 72 |

This scorecard by itself missed the failure. Keep the observations fixed and change the hidden outcome to the lower value. The evaluator cannot see the outcome. A correct test must therefore check the loss of evidence itself, not just the score.
