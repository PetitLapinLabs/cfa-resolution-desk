# First concurrent receiver results

**Eight workers had the highest throughput, but four are the better starting point for the next test.** Going from four to eight increased throughput 14% and raised p99 transaction time 75%. That tradeoff is worth testing on a real workload, not a universal tuning rule.

| Workers | Deliveries/s | Distinct obligations processed/s | Worker time | p50 | p95 | p99 |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 281.5 | 93.8 | 106.56 s | 2.54 ms | 8.49 ms | 12.63 ms |
| 4 | 426.3 | 142.1 | 70.37 s | 8.06 ms | 20.75 ms | 29.93 ms |
| 8 | 487.9 | 162.6 | 61.49 s | 14.04 ms | 36.52 ms | 52.40 ms |

### What was counted

One run per configuration. The **same 10,000 synthetic obligations** across four tenants were seeded in each new schema, not 30,000 different customers. Each obligation received three deliveries: the same request twice and a different ID once. Across three runs, 90,000 queue deliveries finished. That is **not** 90,000 payments.

Per run: 30,000 decisions, 1,000 new simulated effects, 2,000 closed obligations and 8,000 deliberate holds. The holds included 1,000 pending cases. The checker found no duplicates, unexpected effects, scope mismatches, missed eligible effects, false closures or unaccounted jobs in these fixtures. A separate SQL readback matched the counts per tenant and the percentiles. No retries were recorded. Receipts and effects here are rows inside the same database transaction.

This workload uses 50 + 30 **cents**. It is separate from the $80 demonstration. A held delivery is done as queue work, not as customer work. The system has no scheduler to resolve the held cases.

### Measurement boundary

[Protocol published before measurement](https://github.com/PetitLapinLabs/cfa-resolution-desk/blob/3aa089e2f71f4b4591f73a60cc4cef1eec7b01b9/handoff-lab/BENCHMARK-PLAN.md). [Tested code](https://github.com/PetitLapinLabs/cfa-resolution-desk/tree/4f1d818584b7053c1c2cc119cf25875fe58bffb6/handoff-lab) · [Raw reports and audit counts](load-results.json) · [Reproduce the workload](SCALE.md).

One Linux x86-64 host with nine available logical CPUs, Python 3.12.16, psycopg binary 3.3.11 and PostgreSQL 16.2 over local loopback. Shared buffers 64 MB. Fsync, full-page writes and synchronous commit on. Four database suite tests plus a 200-obligation smoke run preceded the measured series in order 1, 4, 8. During initial validation all three worker subtests failed in the SQL verifier because a percent operator was parsed as a driver placeholder. After correction, the test suite passed before the series began.

Throughput includes worker connection setup and final latency persistence, excluding data generation and verification. Latency is the successful transaction attempt through commit, excluding queue wait and retries. The benchmark does not measure HTTP latency, external payment settlement, multi-host performance, long-running load or production availability.

### What would disprove a need for CFA?

An independent review predicted the gate was redundant here. On the pinned code, all eight Boolean input combinations returned exactly the same result as requiring identity, authority and sufficient balance together. The caller already checks those three conditions. **No added decision benefit from the gate was demonstrated.** This is a truth-table comparison, not a timing comparison with the gate removed.

The next comparison should measure recovery time and human interventions against a competent native implementation with stable request keys and independent lookup. Include tenant hot spots, the same request key across tenants, out-of-order corrections and a failure after an external commit. Do not use these numbers to justify live payouts.
