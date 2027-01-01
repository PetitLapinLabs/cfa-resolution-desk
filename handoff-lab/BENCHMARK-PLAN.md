# First PostgreSQL load test: protocol

**Question.** Can more workers finish the same refund queue sooner without a duplicate effect, a payment after revocation, a false close or a legitimate obligation left behind?

The blind challenge is a test of judgment, not a throughput test. The SQLite crash fixture tests a particular loss of acknowledgement. This third experiment will test **concurrent processing on one database host**. It cannot establish multi-region safety or payment network guarantees.

### Fix the inputs before seeing results

- Use a disposable local PostgreSQL instance, synthetic obligations, independent worker connections and a newly isolated schema for each sample. No live processor. Keep fsync, full-page writes and synchronous commit on.
- Test the same workload definition with **1, 4 and 8 workers**. Check the implementation on a smaller smoke batch before attempting 10,000 obligations per configuration. Report the actual delivery count separately from the number of distinct obligations.
- Use the same identities across tenants wherever the fixture permits it. Include a mix of permitted payments, non-payable cases and redeliveries. Keep the demand mix fixed when comparing worker counts.
- Publish every measured configuration, including errors and timeouts. If resources prevent a full run, report the shortfall instead of extrapolating. A single pass is directional only.
- Use aggregate throughput and per-operation p50, p95 and p99. Document exactly which clock is measured, especially whether the latency includes queue wait and setup. Do not infer an end-user latency target or extrapolate daily capacity from a local run.

### Stop conditions

Reject the correctness claim on **any** extra, unauthorized, wrong-recipient or missing required effect, improper close, unexplained lost delivery, or unreconciled count. Distinguish a correctly held obligation from dropped work. Report which conditions are checked by the actual oracle and which remain untested.

After comparing the runs, prefer the smallest worker count that gives comparable throughput. If adding workers slows the queue or worsens tail latency, report it. No threshold here authorizes a production rollout.
