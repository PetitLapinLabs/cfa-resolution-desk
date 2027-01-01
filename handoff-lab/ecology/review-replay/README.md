# Three histories. One ticket.

**A worker disappears. The replacement sees the same open exception. Should it interrupt the reviewer again?**

All three records in [the sample](three-histories.json) show the same current finding and the same acknowledgment. Only the intervening history changes.

| Record | What the owner can establish | Snapshot only | With history |
| --- | --- | --- | --- |
| 17 | Another copy of the same finding | LINK | LINK |
| 18 | A different test failed and nobody reviewed it | LINK | ESCALATE |
| 19 | The record of what happened is incomplete | LINK | ESCALATE |

The distinction in 19 matters. Missing evidence is a reason to check, not proof that a second test failed. These are three alternative histories, not three chronological events.

## Reproduce

From this directory, with Python 3.13 and no dependencies:

```console
python -B review_once.py --input three-histories.json
python -B review_once.py --demo
python -B -m unittest -v test_review_once
```

Compare the first command's parsed JSON with [the observed result](three-histories.expected.json). The demo starts with the [16 night-shift requests](../night-shift.md) and adds the three alternatives above. The tests check all 19 decisions under each policy, as well as malformed records and cross-scope acknowledgments.

| Proposed notices | Original 16 | Three alternatives | Combined |
| --- | ---: | ---: | ---: |
| Notify for every negative | 14 | 3 | 17 |
| State and priority only (`competent`) | 10 | 0 | 10 |
| State, priority and interval checks (`intervention`) | 10 | 2 | 12 |

**No savings over a competent queue were demonstrated.** The two extra notices are intentional. These policies share code. This compares information and rules, not competing products. A native queue supplied the same complete history may match every decision. Cost per verified resolution is unknown: no real tickets were resolved.

## Where the evidence stops

This is an offline triage experiment, not an approval system. The host supplies the current verdict independently of the replay. The program does not call the Ecology evaluator, issue grants, send notifications or close tickets. RECHECK always goes back to the host. Match output rows to input requests; the output does not contain a trusted destination.

The host owns the scope, artifact identity inside the state token, complete history since acknowledgment, duplicate classification, and the meaning of a reviewed event. For rows without a ticket it must first account for any outstanding review in the current verdict and mandatory flag. V1 does not reconstruct event lineage, validate prior acknowledgment against its old deadline, reconcile overlapping requests or authenticate the input. Use only bounded synthetic data. Do not drive a live queue from these results.

[Input contract](REVIEW-REPLAY.md) · [Original exercise](../REVIEW-ONCE.md) · [Measuring actual costs](../ECONOMICS.md)

The [MIT license](LICENSE) here covers this directory only.
