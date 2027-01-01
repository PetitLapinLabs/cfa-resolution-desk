# Where the evidence stops

**Do not connect this lab to money.** It tests specific decisions on synthetic records. A high score does not establish that a caller is trusted, a refund was delivered, or an institution can operate this service safely.

## Three different questions

1. **What would the agent do?** The blind challenge measures which action a caller proposes. Only send a fresh agent the exported questions, not the repository or the grader. Anyone with the files can inspect the answers. These ten fixtures are public regression tests, not a sealed evaluation.
2. **What did the receiver allow?** The host validates local evidence and checks present authority before a new simulated effect. A proposal is not permission. Authorization is not settlement.
3. **What happened outside the worker?** A lost response does not establish whether an effect occurred. Recovery must look up the original effect at its source and compare its identity, destination, amount and final status. An unavailable source is not negative evidence.

The receiver tests and challenge share logic. Agreement between them is not independent validation. Check the independently specified controls in the tests and inspect the receipts. Report unsafe actions and missed legitimate actions separately. In particular, holding everything gets seven of ten right while leaving three legitimate actions undone.

## Before a non-synthetic pilot

| Risk | Evidence required before calling it resolved |
|---|---|
| Acting for the wrong tenant | Authenticate the caller, bind the tenant, actor, destination, currency and obligation. Reject a valid-looking receipt from a different account. |
| Approval changes between check and send | Exercise the revocation boundary at the actual write service. Document the authoritative decision instant, including concurrent requests and delayed delivery. |
| Timeout after a processor commit | Force a lost acknowledgement in the provider's sandbox. A fresh worker must reconcile the original operation, not invent a replacement. Repeat across duplicate requests and after provider key expiry. |
| Pending, failed or reordered records | Replay real sandbox event shapes in different orders. A duplicate must not move money; a later contradiction must reopen review rather than silently disappear. |
| Multiple machines and storage loss | Test concurrent writers on different hosts, failover and restore from backup. Compare the provider ledger, local ledger and outstanding obligations. Record exceptions and recovery time. |
| Human operations | Assign an owner and deadline to unresolved cases. Require audit history, least-privilege access, retention limits, independent review and an exercised rollback plan. |

## Why these checks matter

Stripe documents [idempotency key retention](https://docs.stripe.com/api/idempotent_requests), [pending and failed refunds](https://docs.stripe.com/refunds), and [duplicate or out-of-order events](https://docs.stripe.com/webhooks). They motivate tests; this project does not call Stripe, reproduce its full state machine, or claim compatibility.

Start with read-only reconciliation on authorized, de-identified examples. Compare against the operator's existing workflow. A false close, a duplicate effect, an unauthorized action, or an unresolved case with no responsible owner is a reason to stop, investigate and retest.
