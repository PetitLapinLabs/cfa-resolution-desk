# Biodiverse software: count failures, not votes

Give two workers the same stale export. One reconstructs the ledger in Python. The other uses a different implementation. Both see $80. A separate, newer record shows the last $30 was reversed. Do the two votes win?

**No.** Two computations on one source are useful cross-checks of the computation. They are still one witness to the state of the outside world.

[Run the Python and SQL comparison](BIODIVERSITY.md) · [Trace the impact of a withdrawn report](IMPACT.md)

## Three separate kinds of diversity

| Change | What the experiment can test | What it cannot establish |
|---|---|---|
| Interpreter, algorithm or query | Whether implementation choices disagree on the same record | Whether the record was truthful |
| Source and collection path | Whether independently collected records support the same result | That two feeds do not share a hidden upstream dependency |
| Operator or failure domain | Whether a second path works when the first is unavailable | That the replacement has permission to issue a payment |

The transferable object is the obligation, not the original worker's power to act. Most jobs do not need three models. Start at the expensive boundary: sending money, revoking access or asserting that a promise is complete. Keep the standard of proof fixed there and let implementations compete to meet it.

## A falsifiable standard

1. **Parity:** distinct implementations must agree on clear, supported evidence.
2. **Independence:** copying or renaming a source must not increase the strength of the evidence. Source families have to be assigned by a trusted operator, not asserted by the agent.
3. **Correlated failure:** make both implementations agree on stale information. The system must still know it lacks sufficient evidence.
4. **Recovery:** introduce a current correction. Propagate only the decisions that are no longer justified. Leave unaffected tenants alone.
5. **Utility:** measure correct closures, unwarranted holds, time until correction, correlated errors and operating cost against a simple authoritative lookup. If the extra worker catches nothing, remove it.

This is a research direction, not a claim that all five conditions have been demonstrated. Different pieces of code written with the same authoring system and assumptions can share faults. A demo's separate source labels are not proof of independence in a deployment.

## Background

- [Schneier and Fridman, 08:52](https://youtu.be/NljjYWP_4g0?t=532): the conversation considers software instances that differ instead of repeating one monoculture. The counterexample above is our design, not the speakers' recommendation.
- [Knight and Leveson, *An Experimental Evaluation of the Assumption of Independence in Multi-Version Programming*](https://people.cs.rutgers.edu/~uli/cs673/papers/EvaluationMultiVersionProgramming86.pdf): in an experiment with 27 independently developed versions, joint failures were more common than the independence assumption predicted.
- [Ethereum client diversity](https://ethereum.org/developers/docs/nodes-and-clients/client-diversity/) illustrates separate teams and languages under a common specification. A shared specification can also propagate a shared mistake.
- [W3C PROV-DM](https://www.w3.org/TR/prov-dm/) offers vocabulary for derivation and invalidation. Trace an assertion back to the evidence it used before deciding what to reopen.
