# Review-once shadow replay

Run `python -B review_once.py --demo` for JSON proposals and counts.
Run `python -B -m unittest test_review_once` for the independent oracle.
Run `python -B review_once.py --input cases.json` to read a synthetic JSON array matching `demo()`.

Each row supplies id, now, scope, current, mandatory, ticket and audit.
Times are nonnegative integer UTC minutes. Scope contains tenant, domain, work and obligation.
Current and acknowledged snapshots contain state, epoch, due, verdict and grant.
State binds facts, revisions, availability, freshness, rule, affected scope, reviewer and escalation state.
X1 means missing run, X2 contradiction, X3 retained objection with offline path, Y1 missing publisher record and Z1 ready.

Null ticket explicitly confirms absence. An open ticket binds its ID and scope to its latest ACK.
Null ACK means uncertain delivery. Audit binds the ticket and scope to the exact inclusive ACK-to-now interval.
Complete must be true. Events carry at, kind and reviewed. Reviewed means owner-confirmed disposition of the objection.
The three added rows are alternative histories with identical current snapshots and ACKs.

The host supplies trusted current verdicts, state and owner history on every request.
These inputs have no cryptographic authentication. Worker claims and replay output cannot establish evidence.
No queue mutations, approvals, notifications, network calls or persistent replay state occur.

Noisy proposes a notice for every negative. Competent compares current state and priority without interval history.
Intervention additionally requires complete history and escalates unresolved independent failures.
Only OPEN, UPDATE and ESCALATE count as proposed notices. Both positives require fresh host checks.

Original 16 proposed notices are 14, 10 and 10 respectively, a tie against competent deduplication.
Across 19 they are 17, 10 and 12. Competent misses the objection and coverage gap, with no mandatory miss.
The other modes suppress no required notices. Extra escalations provide no incremental notice saving.
Cost per verified resolution is unknown. Synthetic proposals establish neither measured savings nor completed resolutions.
