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
Null ACK means uncertain delivery. An ACK must precede its own snapshot deadline and be no later than now. Audit binds the ticket and scope to the exact inclusive ACK-to-now interval.
Complete must be true. Events carry at, kind and reviewed. Reviewed means the owner confirmed a reviewed disposition of the objection. Notification alone does not qualify.
The three added rows are alternative histories with identical current snapshots and ACKs.

The host supplies trusted current verdicts, state and owner history on every request.
These inputs have no cryptographic authentication. Worker claims and replay output cannot establish evidence.
No queue mutations, approvals, notifications, network calls or persistent replay state occur.

Noisy proposes a notice for every negative. The historical `competent` label denotes snapshot-only deduplication without interval history.
`native` is the fully informed reference. It shares strict validation with `intervention` and independently decides valid requests from host facts.
Both require complete linked history and escalate unresolved independent failures even on positives. Valid positives require RECHECK, including linked positives.
Only OPEN, UPDATE and ESCALATE count as proposed notices. Valid non-escalated linked decisions include a scope-checked `ticket_ref`. Escalations omit input identifiers.

In noisy, competent, native and intervention order, proposed notices total 14, 10, 10 and 10 on the original 16 rows and 17, 10, 12 and 12 on all 19.
`notice_comparison` compares intervention with native. Both tie at 3 OPEN, 5 LINK, 3 UPDATE, 6 ESCALATE and 2 RECHECK across 19 rows.
Only `--demo` reports `missed_notices` as one-based row numbers against the fixed oracle. Competent misses rows 18 and 19, the objection and coverage gap. All other lists are empty. Host input is never graded.
Cost per verified resolution is unknown. Synthetic proposals establish neither measured savings nor completed resolutions.

The MIT license applies only to the new replay files `review_once.py`, `test_review_once.py` and `REVIEW-REPLAY.md`. Existing files retain their licenses.
