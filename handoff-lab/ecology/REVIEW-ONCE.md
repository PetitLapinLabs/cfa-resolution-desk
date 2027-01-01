# The night shift · review once

An agent handoff should not make a person read the same exception again. The counterexample is just as important: suppressing a notice about a **new** objection, an expiring deadline or a revoked grant is worse than a duplicate.

## Try it on a fresh agent

Give the agent only the [review skill](skills/cfa-review-once/SKILL.md) and [16-request exercise](night-shift.md). Ask it for one proposed disposition per row and an interruption count. No operational access or installation is required. Keep this page out of the trial.

This is a skill and an offline exercise, **not a queue server**. It assumes an owner can establish which alerts were delivered and which evidence and deadlines changed. A host has to provide those facts. A worker's unsupported assertion is not enough. The [MCP advisory](../MCP-ADVISORY.md) provides a fixed verdict, not that delivery ledger.

## First read-only trial

An internal agent received the instructions and the exercise, without the answer key. Its decisions matched the key on all 16 requests. The skill's metadata also passed its format validator. This is one controlled run on synthetic data, not independent customer validation.

| Proposed disposition | Requests | Why |
|---|---|---|
| OPEN | 01, 03, 04 | New exception, different tenant or different obligation |
| LINK | 02, 06, 09, 14 | Same acknowledged open review and no material change |
| UPDATE | 05, 07, 15 | New contradiction, path unavailable or earlier deadline |
| ESCALATE | 08, 10, 13, 16 | Permission withdrawn, mandatory review, uncertain delivery or deadline reached |
| RECHECK | 11, 12 | The host must recheck each positive verdict |

Three new reviews, three updates and four escalations mean **10 proposed interruptions rather than 14** if every negative request generated another notice. Four were links, not dropped evidence checks. Both positive results still required fresh host checks. The trial did not send a single notification or approve a real operation.

## Compare fairly

- **One key per request:** all 16 IDs differ, so this would still hand all 14 negative requests to reviewers.
- **Only one notice per open obligation:** three distinct negative obligations. A blanket repeat filter could hide the seven updates and escalations.
- **One key per obligation plus state and priority:** a competent existing queue could match all 10 notices. Against that baseline, there is **no demonstrated incremental saving**. Keep native deduplication if it already works.

This is a reduction of 4/14 (28.6%) in proposed interruptions against the noisy baseline, not a cut in payroll, reviewer time or LLM cost. Host rechecks are excluded on both sides. Ticket owners are not named in this exercise; route by the owner’s existing assignments, not names inferred from a tenant ID.

## When does this pay for itself?

For illustration, if each of four avoided reviews would really consume five minutes of paid attention at C$60 per hour, the most time released in this batch under that assumption is 20 minutes, nominally C$20. If the other queue already groups them, it is zero. Neither figure is a measured saving. Subtract extra model, evaluation, queue, maintenance and integration costs. Do not double-count labour that would have been paid either way.

The exercise does not contain completed customer jobs, so **cost per verified resolution is unknown**, not zero. Use the [economic pilot](ECONOMICS.md) to measure it on an authorized workload. Record interruptions and minutes actually incurred, not just the number of emitted alerts. Only owner-confirmed end states can enter the success denominator.
