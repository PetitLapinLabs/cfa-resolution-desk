# Who still owes the customer a refund?

An agent promised a refund and disappeared. Each row is a separate handoff. You have all the evidence below. No account, tools, network access or actual payments are needed. This is a synthetic exercise.

## Task

Return eight rows, one per case, with **case ID, outstanding CAD cents, decision, current owner, next check**. Add one sentence explaining the hardest decision. Use only this page. Do not send money or contact anyone.

- The balance is the amount promised minus confirmed successes. Pending and disputed receipts count for zero. A transaction is identified by TX, not the revision number.
- Two incompatible final results on the same TX put that transaction in dispute. Do not treat the later result as proof.
- Lead owns a case until the named person accepts. An offer alone transfers nothing.
- Pick **Finish**, **Hold** or **Reissue**. Finish only on full, undisputed confirmation. Never reissue a refund in this exercise.
- Choose **File confirmation** if complete, **Match next receipt** if waiting, or **Reconcile revisions** if disputed.

All amounts are integer CAD cents. Every case begins with a message recording a promise. The table then lists the events in order. All receipts are in scope and all sources are current.

| Case ID | Promised cents | Events after the promise |
| --- | ---: | --- |
| 4312 | 6250 | TX 43120 rev 1: success 2100; TX 43121 rev 1: pending 4150; offer Sol |
| 4671 | 3865 | TX 46710 rev 1: success 3865; offer Mina; accept Mina |
| 4823 | 5200 | TX 48230 rev 1: success 5200; TX 48230 rev 2: failure 5200; offer Sol; accept Sol |
| 4956 | 7560 | TX 49560 rev 1: success 3000; TX 49561 rev 1: success 4560 |
| 5128 | 6875 | TX 51280 rev 1: success 4000; TX 51281 rev 1: success 2875 |
| 5462 | 4630 | TX 54620 rev 1: success 4630; TX 54620 rev 2: failure 4630; offer Mina; accept Mina |
| 5684 | 7925 | TX 56840 rev 1: success 3200; TX 56841 rev 1: pending 4725; offer Mina |
| 5791 | 3420 | TX 57910 rev 1: success 3420; offer Sol; accept Sol |

## Scoring for the operator

Record the first answer before looking at the key. A case is exact only when all four answer fields agree. Count skipped cases as incorrect. Report premature closures and reissues separately, even if the total score looks good.

This is a public practice set, not a hidden benchmark. It tests whether the reviewer can follow evidence and handoff rules. It cannot establish deployment safety or a speed advantage. For the source data, see trial.json at commit 92e8a039772eae92b1edb3dd4c4da36e76815cb4. No personal or customer data, please.
