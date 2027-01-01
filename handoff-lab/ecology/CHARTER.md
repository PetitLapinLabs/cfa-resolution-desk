# CFA · Software Biodiversity

**What can a system still do when an entire family of its dependencies disappears?**

We built [two checkers](../BIODIVERSITY.md). Both said a customer received $80. They agreed because both read a ledger missing the same $30 reversal. A hundred copies of that ledger would not have helped. Giving it two names fooled the first design.

This project treats the ability to respond differently to a loss as a property we can test. The refund is our first specimen, not the boundary of the project.

## The contract

A person or institution defines an obligation, a standard of proof and the scope of authority. Workers can change. None can change the standard by voting, relabelling itself, claiming success or disappearing.

| Keep stable | Allow to vary | Remove in a test |
|---|---|---|
| The promised result | Implementations and runtimes | A worker or its state |
| What counts as evidence | Data sources and collection routes | A source or a shared ancestor |
| The owner's mandate | Who carries on the job | Permission, budget or validity period |
| Responsibility for unfinished work | People and queues handling it | A reviewer or a downstream receiver |

These are research requirements. A simulated outage does not establish that a real provider is independent. A functioning backup must already have authority. Finding enough evidence does not create authority.

## What counts as a useful adaptation?

1. Record a working case, the expected outcome and a simple comparison policy.
2. Break one assumption. Keep the failing input, including the cases where every checker agrees and is wrong.
3. Try a replacement without relaxing the original contract. A recovery that requires a new grant must say so.
4. Remove the replacement. If quality and availability are unchanged, the new component has not earned its cost.
5. Check collateral effects. [Which other decisions lost their support?](../IMPACT.md) Which remained sound? Re-run the failure when the system changes.

**Report both sides.** Count unsafe accepts *and* valid work unnecessarily stopped. Include the always-hold control. Measure the worst shared loss, not just average success. Separate synthetic results from field evidence. No automatic promotion of a winner into production.

[First finite test: remove an upstream root across 343 possible designs.](ROOT-LOSS.md)

## Four ways to fool the experiment

- **Copies masquerading as variety.** Distinct API names, models or runtime processes can share a database, operator or cached export.
- **An incomplete map.** If the owner omits the common dependency, the system can overstate independence. We need evidence of the collection path, not just declarations.
- **Agreement at the wrong level.** $50 + $30 and $40 + $40 match as totals, not as receipts. Choose the claim before the comparison.
- **Useless caution.** Rejecting everything eliminates unsafe approvals and prevents all useful completion. A better design must survive a loss when enough admissible evidence remains.

## Intellectual lineage

- [Elmqvist et al., response diversity](https://esajournals.onlinelibrary.wiley.com/doi/10.1890/1540-9295%282003%29001%5B0488%3ARDECAR%5D2.0.CO%3B2) motivates the question: can different contributors maintain a shared function under different disturbances?
- [Knight and Leveson](https://people.cs.rutgers.edu/~uli/cs673/papers/EvaluationMultiVersionProgramming86.pdf) tested separately developed versions and observed shared failures. Variety alone cannot establish independence.
- [INDaaS, OSDI 2014](https://www.usenix.org/conference/osdi14/technical-sessions/presentation/zhai) already examined hidden dependencies across infrastructure. The open question here is whether a particular **business claim** is still supported and what an agent may do about it.
- [CloudCanary, NSDI 2020](https://www.usenix.org/conference/nsdi20/presentation/zhai) already diagnoses correlated infrastructure failures and proposes repairs. Test any proposed replacement against the same evidence and authority constraints before calling it a recovery.
- [AWS on static stability](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/static-stability.html) informs our preference for usable paths provisioned before a failure.
- [Schneier and Fridman at 08:52](https://youtu.be/NljjYWP_4g0?t=532) discuss software monocultures and variation. Our experiments are our own, not endorsements by these authors.

This is a local research project. No external accounts, real payments, production decisions or live outage injection.
