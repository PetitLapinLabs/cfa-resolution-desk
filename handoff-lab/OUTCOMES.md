# What the release test should catch

## The release decision

An engineering team rolls a new agent model or retry policy out to many merchants. Should it ship? A plausible answer from the model is not proof that the right customer actually got the right remedy, or that unresolved cases still have an owner.

**Design goal:** a customer-run check on each agent release. It compares the original scoped commitment with the receiver's independent records after a failure and handoff. It should work with the buyer's existing payment provider, agent framework and logs. No custody, production access or exported customer records are needed for the initial synthetic evaluation.

## One incident, two different limits

A customer paid **$150**, but the merchant promised an **$80** refund. The first $50 posts. The processor accepts the final $30 and the caller disappears. A replacement sees $50 locally and sends another $30 under a different request ID. **$110 can be below the charge cap and still be $30 too much.** A fixture where the original charge is only $80 can accidentally rely on the provider to prevent that mistake.

This is a hypothetical failure, not a report of a merchant incident. Stripe documents [the charge limit and pending refunds](https://docs.stripe.com/refunds), [idempotency-key retention](https://docs.stripe.com/api/idempotent_requests) and [duplicate or reordered notifications](https://docs.stripe.com/webhooks). Its [refund sandbox](https://docs.stripe.com/testing#refunds) also has a success-then-failure case. A legitimate reversal must reopen the unresolved amount with an accountable owner, not quietly create another payment.

## Comparison against existing tools

- [Postcept](https://postcept.com/pricing) offers outcome rechecks and reversal monitoring. Compare exception coverage, not just the existence of a dashboard.
- [Call4Agents](https://github.com/salahmakboul/call4agents) already addresses crash-safe tool execution. Reuse durable invocation controls rather than reimplementing an agent runtime.
- [Promptfoo](https://www.promptfoo.dev/) already supports CI evaluation. A narrow, independently verifiable business-outcome test should fit an existing release pipeline.

These are vendor descriptions, not head-to-head results. Compare a candidate against **native idempotency with a stable key plus authoritative reconciliation** using identical scenarios, not against only a naive retry loop. Include the deliberately faulty implementation to prove the test can actually fail. If the competent baseline ties, a new product needs to reduce integration or investigation time without degrading coverage.

## What to prove next

1. Replace fixture-specific amounts and receipt slots with one versioned obligation contract. Bind tenant, obligation, currency, payee, actor, authority version and exact requested effect. Reject an altered payload under a reused key.
2. In a separate process, capture receiver evidence independently of the agent. Exercise loss before dispatch and after commit, revocation races, delayed or inconsistent receipts, and reversals. Unsupported evidence is **unknown**, never permission to pay.
3. Distinguish a processed queue message from a resolved customer obligation. Assign a review owner, next check and deadline to every unresolved item. Measure time to resolution, hold age, interventions and reopening, not just queue throughput.
4. Move beyond a single host. Compare mixed and hot-tenant traffic, repeated keys across tenants, failover, recovery and retries under the same work mix. Measure end-to-end latency including queue time.

