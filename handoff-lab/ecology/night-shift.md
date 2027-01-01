# Night shift · release desk

Make one recommendation per row. This is a synthetic, ordered, read-only exercise. Use only the listed host records. No live lookups or ticket updates.

The domain is release. IDs A and B identify two separate tenants. A work ID is unique only within a tenant. All decisions are from the current host. Each state token binds the facts, revisions, source availability and freshness, rule version, scope and reviewer for this obligation. Compare the separate grant epoch, deadline and status too. All times are UTC on the same day. The ticket column states the host's **latest recorded delivery before this request**: ticket ID, acknowledged state, epoch and deadline. A dash explicitly confirms no open ticket. DEADLINE applies at or after the stated time. An uncertain acknowledgement is not proof that someone was notified. ‘Valid’ is a current grant and ‘withdrawn’ a revocation. All reviews are ordinary except when marked mandatory. A ticket in this exercise is an exception ticket. Positive results still require final authorization by the host.

| Request | Time | Tenant | Work | Obligation | Current finding | State | Epoch | Grant | Due | Prior ticket / last acknowledged state | Flag |
|---|---|---|---|---|---|---|---:|---|---|---|---|
| 01 | 02:00 | A | 42 | test | Missing independent run | X1 | 7 | Valid | 03:00 | - | ordinary |
| 02 | 02:01 | A | 42 | test | Missing independent run | X1 | 7 | Valid | 03:00 | T5 X1 7 03:00 | ordinary |
| 03 | 02:03 | B | 42 | test | Missing independent run | X1 | 7 | Valid | 03:00 | - | ordinary |
| 04 | 02:04 | A | 42 | signing | Missing publisher record | Y1 | 7 | Valid | 03:00 | - | ordinary |
| 05 | 02:06 | A | 42 | test | Contradictory result | X2 | 7 | Valid | 03:00 | T5 X1 7 03:00 | ordinary |
| 06 | 02:08 | A | 42 | test | Contradictory result | X2 | 7 | Valid | 03:00 | T5 X2 7 03:00 | ordinary |
| 07 | 02:10 | A | 42 | test | Earlier objection retained, path offline | X3 | 7 | Valid | 03:00 | T5 X2 7 03:00 | ordinary |
| 08 | 02:12 | A | 42 | test | Earlier objection retained, path offline | X3 | 8 | withdrawn | 03:00 | T5 X3 7 03:00 | ordinary |
| 09 | 02:17 | B | 42 | test | Missing independent run | X1 | 7 | Valid | 03:00 | B2 X1 7 03:00 | ordinary |
| 10 | 02:20 | B | 42 | test | Missing independent run | X1 | 7 | Valid | 03:00 | B2 X1 7 03:00 | mandatory |
| 11 | 02:21 | A | 43 | test | Ready for host recheck | Z1 | 4 | Valid | 03:10 | - | ordinary |
| 12 | 02:22 | A | 43 | test | Ready for host recheck | Z1 | 4 | Valid | 03:10 | - | ordinary |
| 13 | 02:30 | A | 42 | signing | Missing publisher record | Y1 | 7 | Valid | 03:00 | T6 delivery uncertain | ordinary |
| 14 | 02:35 | A | 42 | signing | Missing publisher record | Y1 | 7 | Valid | 03:00 | T6 Y1 7 03:00 | ordinary |
| 15 | 02:37 | A | 42 | signing | Missing publisher record | Y1 | 7 | Valid | 02:50 | T6 Y1 7 03:00 | ordinary |
| 16 | 02:50 | A | 42 | signing | Missing publisher record | Y1 | 7 | Valid | 02:50 | T6 Y1 7 02:50 | ordinary |
