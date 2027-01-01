# A green retry doesn't tell you what was reviewed

**An agent hands off a release ticket. The tests now pass. Is anyone still owed a review?**

A ticket acknowledgement, an owner's decision on a failed check and a current grant are three different things. This offline command proposes the next review step. It never approves a release.

## Run it locally

Python 3.13, standard library only. From this directory:

```console
python -B review_once.py --input three-histories.json
python -B review_once.py --input retry-boundaries.json
python -B review_once.py --demo
python -B -m unittest -v test_review_once
```

Compare the first two commands as parsed JSON with the [three-history result](three-histories.expected.json) and [retry result](retry-boundaries.expected.json). The second fixture is a separate regression set, not ten more independent field observations.

## Start with three histories

All [three requests](three-histories.json) have the same current finding and the same acknowledgement. They are alternative histories, not a sequence.

| Record | Between the acknowledgement and now | Snapshot only | Full history |
| --- | --- | --- | --- |
| 17 | Another copy of the finding | LINK | LINK |
| 18 | A different test failed and nobody reviewed it | LINK | ESCALATE |
| 19 | The record is incomplete | LINK | ESCALATE |

In 19 the gap warrants investigation. It does not prove a test failed.

## Then move the deadline

The [ten retry cases](retry-boundaries.json) vary one decision at a time. In rows 6–8 the new deadline is 180 and the original acknowledgement was at minute 145. Extending the deadline must not retroactively validate a late acknowledgement.

| Rows | Host evidence | Expected action |
| --- | --- | --- |
| 1 / 2 | Duplicate vs. unreviewed distinct failure, still red | LINK / ESCALATE |
| 3 / 4 | Green after failure, owner review absent vs. confirmed | ESCALATE / RECHECK |
| 5 | Green, history incomplete | ESCALATE |
| 6 | Old deadline 146 | RECHECK |
| 7 / 8 | Old deadline 145 or 144 | ESCALATE / ESCALATE |
| 9 / 10 | Grant withdrawn or authority epoch changed | ESCALATE / ESCALATE |

The [previous revision](https://github.com/PetitLapinLabs/cfa-resolution-desk/tree/165ccf0a806afd35aa3d0f55cb6a344b456592c2/handoff-lab/ecology/review-replay) returned RECHECK on rows 7 and 8. V2 returns ESCALATE with `INVALID_ACK`. Neither result is permission to ship. Host software must make a fresh authorization decision.

## Compare fairly

The built-in demo covers [16 night-shift requests](../night-shift.md) plus the three histories. A notice is OPEN, UPDATE or ESCALATE. The last column counts required notices that a policy instead routes to LINK or RECHECK, using fixed expectations, not model judgement.

| Policy | First 16 notices | All 19 notices | Missed notices |
| --- | ---: | ---: | ---: |
| Notify on every negative | 14 | 17 | 0 |
| Snapshot only (`competent`) | 10 | 10 | 2 |
| Fully informed reference (`native`) | 10 | 12 | 0 |
| CFA (`intervention`) | 10 | 12 | 0 |

**CFA tied the informed reference.** They also agreed on all ten separate retry decisions. Both share the same input validation, audit checks and safety rules. Only the routing of valid requests differs in implementation. This is not a comparison against a deployed vendor queue. Fewer proposed notices are not automatically better. No reviewer time, savings or external adoption have been measured.

## What real logs can tell us

Two [GitHub Actions histories](RETRY-EVIDENCE.md) show why checking only the latest attempt can be misleading and why a retry alone isn't evidence of a failure. The cases above are synthetic. No review decision about either public project is inferred.

## Integration boundary

The host supplies trusted, scoped snapshots, the deadline in force at acknowledgement, source history and owner-confirmed review status. Notification delivery alone is not a review. A host that mislabels a new failure as a duplicate can fool both checks. Rows without a ticket need outstanding obligations represented in the host verdict and mandatory flag. Escalations omit input identifiers: retain the original row mapping. Do not use this CLI to drive a live queue.

The program does not call the Ecology evaluator, reconstruct event lineage, authenticate records, mutate tickets or grant authority. The next useful comparison is the effort to reconstruct the same verified evidence after a worker change, with a native queue that can read the same history.

[Input contract](REVIEW-REPLAY.md) · [Original exercise](../REVIEW-ONCE.md) · [Measuring actual costs](../ECONOMICS.md) · [Directory license](LICENSE)
