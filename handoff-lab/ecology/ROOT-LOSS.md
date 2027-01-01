# Remove a root, not a random worker

Three reports can be three copies of one observation. A more revealing experiment is to leave the workers alone and remove the resource on which several of them depend.

## A small exhaustible world

Take three labelled channels A, B and C. Each has a distinct immediate source. Behind each is one of the seven nonempty subsets of three shared upstream roots. All reports agree, and freshness, scope and authority are fixed. To proceed we need two observations without a common declared dependency. An observation is lost if it needs any failed root.

There are **343** labelled dependency maps: seven choices for A, seven for B, seven for C. We keep permutations because channel order should not affect the result.

| Upstream roots | A | B | C | Before the failure | Remove root 1 |
|---|---|---|---|---|---|
| Separate | 1 | 2 | 3 | Any pair | B and C survive |
| Mixed | 1, 2 | 1 | 2 | B and C only | Only C survives |
| Shared | 1 | 1 | 1 | No independent pair | No observations |

Starting with the first channel and insisting on pairing it with another would reject the mixed case. A real backup is a **set of compatible paths**, not a list of names.

## Expectations before testing

Check all three pairs, then repeat after removal of each root. The combinatorial reference counts are:

- **168** maps have an independent pair before a failure. In **30** of these, A is not part of any qualifying pair.
- **6** maps retain an independent pair after *every* single-root loss: exactly the six assignments of three different singleton roots.
- **90** maps retain a pair after just one of the three possible losses.
- **247** retain none after any of the three losses, including **175** which lacked an independent pair even to start with.

The six cases are easy to verify by hand. Remove root 1. A pair can survive only if there are two channels depending solely on 2 and 3 respectively. Impose the analogous requirement for removing 2 and 3, and the three channels must occupy all three singleton roots. No probabilistic independence assumption is needed.

**These counts describe a finite design space, not the probability that real software will fail.** A real service can have an unrecorded common dependency, incorrect observations or a policy that needs more than two sources.

## Result

Run `python -B topology_probe.py` from `handoff-lab/`. Its [saved result](../topology-report.json) matched all four reference counts. The separate reverse-order replay is reported in [Results](RESULTS.md).
