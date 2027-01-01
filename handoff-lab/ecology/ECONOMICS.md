# Who pays for a second review?

**Buyer:** the owner of a team that has to resolve disputed work across systems.  
**Pilot question:** can the team correctly finish the same work with fewer repeated human interruptions, without missing a material change?

If every agent opens a new review of the same unresolved fact, a cheaper model does not fix the queue. If an existing queue already handles this well, CFA has to beat that queue, not a straw man.

## Why measure this cost?

- In a [banking support example](https://www.mckinsey.com/capabilities/quantumblack/our-insights/where-ai-agents-pay-off-a-practical-guide-to-the-economics-of-agentic-workflows), McKinsey puts human oversight at 70–75% of **variable** run costs and tokens at 20–25%. Not an industry average. The same article identifies fixed infrastructure, orchestration and maintenance costs. These change the break-even point.
- [Workday and Hanover](https://newsroom.workday.com/2026-01-14-New-Workday-Research-Companies-Are-Leaving-AI-Gains-on-the-Table) surveyed 3,200 people. Respondents' corrections and checks absorbed nearly 40% of their reported AI time savings. This is a survey about AI work in general, not a measurement of duplicate tickets.
- [LangChain](https://www.langchain.com/2026-state-of-agent-engineering) found quality was a more common barrier to production than cost. Avoiding the work by letting errors through fails the test.
- [FinOps Foundation](https://www.finops.org/wg/genai-finops-how-token-pricing-really-works/) describes measuring cost per successful result. [PagerDuty](https://docs.pagerduty.com/incident-management/incidents/event-management) already groups events with the same deduplication key. Neither counting costs nor grouping events is itself a new product.

These are reasons to test. They do not show what this problem costs any particular organization.

## A fair shadow pilot

Use one authorized queue, e.g. a release engineering team. An agent submits a release for review. A second agent picks up the same work after a restart. The tests are unchanged. Later a failing test appears, or approval expires. The owner wants one open review of the original problem and prompt notice of the change.

1. **Freeze the evaluation.** Define a job ID, the business outcome, required review, authority expiry, deadline, and what must trigger a new notification. Label cases without seeing the candidate policy's output. Include reversals and wrong-but-unanimous evidence. Split by job, not request.
2. **Observe without intervening.** Keep the existing queue authoritative. Use only synthetic or authorized, minimized exports in a trusted environment. No agents get raw customer details, credentials or permissions from this lab. Do not log sensitive evidence in an analytics export.
3. **Compare on identical inputs.** Replay current handling, the existing system’s native deduplication, a simple exact request key, and CFA. Keep deadlines, thresholds, mandatory controls and eligibility the same. Measure repeated human *touches* rather than assuming that every alert took an operator’s time.
4. **Charge each system its full cost.** Include all attempted runs, model and tool calls, retries, API and platform fees, review and remediation time, and the extra cost of CFA. Allocate fixed integration, maintenance and operating costs over a stated horizon. Do not count a fee twice if a trace total already includes it.
5. **Reconcile results externally.** Credit each unique job once, only after the owner confirms it was correctly resolved. A valid hold may be the right immediate decision but is not a finished job. Track outstanding age, reopenings and incorrect releases separately. Measure effects on the tail, not just the median.

### Decision rule

- Stop on any missed mandatory review or newly suppressed material change. A cost advantage cannot waive this rule.
- Divide total cost, including failed attempts, by unique correctly resolved jobs. For zero correct resolutions report **undefined**. Compare at the same workload and completion horizon. Report dollars and minutes separately.
- The maximum justifiable price is the **measured** cost difference versus the best acceptable alternative, less integration and operating costs not already included. Time released is capacity, not cash saved. If another system already removes the same repeats for less, use it instead.
- Do not publish customer savings from fixtures. Before accepting a paid rollout, reproduce on unseen work and require unchanged or better correctness, completion and deadlines. A small sample with no observed misses is not evidence of zero risk.

### Data to retain locally for the comparison

For each job: pseudonymous owner and work identifiers, start and deadline, task type, review policy version and authorization version, input revision, notification reason, timestamps, charged usage, reviewer minutes, final owner-verified outcome and time, reopening status. Keep the link to underlying records with the owner. A request identifier is not a job identifier.

## A negative control from our own releases

We checked the four completed Pages workflows visible in this repository when the study ran. Each had one recorded attempt and three successful jobs.

| Actions run | Commit | Jobs checked |
|---|---|---|
| [53100656351](https://github.com/PetitLapinLabs/cfa-resolution-desk/actions/runs/53100656351) | `803c63dc` | 3 |
| [53097752729](https://github.com/PetitLapinLabs/cfa-resolution-desk/actions/runs/53097752729) | `c99e6d8c` | 3 |
| [53094652717](https://github.com/PetitLapinLabs/cfa-resolution-desk/actions/runs/53094652717) | `7c6ca77b` | 3 |
| [52837652459](https://github.com/PetitLapinLabs/cfa-resolution-desk/actions/runs/52837652459) | `a08b8f14` | 3 |

Each workflow result and its job summary produced two green views but only one origin. In the [two-source exercise](examples/github-run.json), all four returned REVIEW; counting labels alone returned READY. These are real deployment records evaluated against a hypothetical requirement for independent checks. They are not reports of failed deployments.

**Zero duplicate jobs established.** The four releases had distinct commit IDs. Two views of one run prove nothing about how many times a human reviewed it. We measured no reviewer time here and claim no financial saving. To test rework, use separate request and review histories with observed operator touches.
