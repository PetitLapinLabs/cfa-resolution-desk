# When a closed case becomes wrong

**Question:** if a model disappears, can another process discover that yesterday’s correct decision is no longer true?

In the [original crash exercise](RELAY.md), a confirmed close is terminal. That is a useful way to test duplicate suppression, but not an adequate model for a payment that can subsequently fail. [Releasecheck](RELEASECHECK.md) checks a submitted account of what happened. Here we want to reconstruct the outcome from records supplied separately from the agent’s claim.

## Why test this?

- In [Lex Fridman #508 at 1:36:03](https://youtu.be/NljjYWP_4g0?t=5763), Bruce Schneier discusses what happens before and after a failure. [At 1:37:20](https://youtu.be/NljjYWP_4g0?t=5840) he distinguishes the experience of being secure from the actual condition. [At 2:14:05](https://youtu.be/NljjYWP_4g0?t=8045) he asks how systems can repair themselves. [Official transcript](https://lexfridman.com/bruce-schneier-transcript). Our interpretation: the system may repair its record of a promise without gaining permission to move money.
- Schneier’s [Building Trustworthy AI Agents](https://www.schneier.com/wp-content/uploads/2025/12/Building-Trustworthy-AI-Agents-IEEE-SP.pdf) argues for user control over data usable across models. [NIST's agent identity design tenets](https://www.nist.gov/blogs/cybersecurity-insights/design-tenets-agent-identity-management-systems) discuss evidence held outside an agent’s control. Three files are **not** three independent systems if one actor can change all three.
- [Anthropic’s evaluation guide](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) separates a transcript from the outcome in the environment. Extend the test in time: check whether a good outcome **remains** good.
- [Stripe’s sandbox documentation](https://docs.stripe.com/testing#refunds) describes a refund that first reports success and later fails. [Its webhook guide](https://docs.stripe.com/webhooks#event-ordering) warns about duplicate and reordered events. The cases below are synthetic. They do not use Stripe’s API, and a fixture revision is not a native Stripe sequence number.
- [Postcept](https://postcept.com/pricing) already advertises rechecks and reversal monitoring. This exercise tests an open, portable way to reproduce a failure. It does not establish novelty, lower costs or better performance than an existing service.

## Checks to run before a release

The original charge is $150. The customer is promised $80 back to the original card.

| Observation | What a reviewer must be able to establish |
|---|---|
| $50 confirmed, $30 pending; agent says done | The claim is premature. No second payment. |
| Original $30 settles | $80 confirmed; no new payment by the checker. |
| A later event reverses that $30 | Reopen $30, with a responsible reviewer and deadline. |
| Old success arrives after the reversal | Keep the case open. Delivery order cannot outweigh better evidence. |
| A real correction covers the gap | Clear the case only with current, complete, matching evidence. |
| $110 returned on the $150 charge | Expose the $30 excess even though the charge cap was respected. |

Test duplicate delivery, conflicting versions, stale or absent proof, a wrong destination and repeated external IDs in different tenants. Changing only the agent's assertion cannot alter confirmed money. Test a genuine success alongside failures: a system that holds everything is not useful.

## Deployment boundary

Keep payment credentials out of the reviewer. Bind provider-specific receipt identifiers and authenticated source records outside the agent. If ordering or completeness cannot be established, collect authoritative evidence or send the case to review. Do not treat a newly arrived message as automatically newer. Before production, demonstrate isolation, an immutable audit trail, a real owner accepting escalations, and measured time to repair across independently operated systems.
