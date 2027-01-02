# Resume a CFA-Agent review

`cfa_resume.py` adds persistent, offline review to the [CFA Agent dialogue](./CFA-AGENT.md). Separate Python processes can resume the same synthetic incident, replay committed requests and receive corrections when the trusted host replaces evidence.

This is an offline-only synthetic demonstration. The previous unshipped database format is incompatible. Initialize a new file at an unused path. No migration is provided. No live model, network access or user actions are involved. `action_allowed` is always `false`.

## Reproduce the review

From `handoff-lab` in PowerShell, use Python 3.13 and a new, unused path `desk1.db`. Run each command in order and compare the JSON responses with the table below.

### 1. Initialize the incident as the trusted host

```powershell
python -B -S -c "import cfa_resume as r; r.initialize('desk1.db', 'desk1', 'verified')"
```

### 2. Challenge twice in separate agent processes

```powershell
echo '{"case_id":"desk1","request_id":"rev1","intent":"CHALLENGE"}' | python -B -S cfa_resume.py --db desk1.db
echo '{"case_id":"desk1","request_id":"rev1","intent":"CHALLENGE"}' | python -B -S cfa_resume.py --db desk1.db
```

### 3. Publish corrected evidence as the host, then retry

```powershell
python -B -S -c "import cfa_resume as r; r.publish('desk1.db', 'silent', 2)"
echo '{"case_id":"desk1","request_id":"rev1","intent":"CHALLENGE"}' | python -B -S cfa_resume.py --db desk1.db
```

### 4. Retry a lost correction before revocation

Suppose the revision 2 turn committed but its reply was lost. Repeat the same request in a fresh process.

```powershell
echo '{"case_id":"desk1","request_id":"rev1","intent":"CHALLENGE"}' | python -B -S cfa_resume.py --db desk1.db
```

### 5. Revoke permanently as the host, then retry

```powershell
python -B -S -c "import cfa_resume as r; r.revoke('desk1.db')"
echo '{"case_id":"desk1","request_id":"rev1","intent":"CHALLENGE"}' | python -B -S cfa_resume.py --db desk1.db
```

## Verify the responses

| Turn | Expected result | Replay | Charge | Retracts revision |
|---|---|---|---|---|
| First | `condition_resolved`, revision 1 | `false` | 3 | `null` |
| Retry | Same result, revision 1 | `true` | 0 | `null` |
| Published | `inconclusive`, revision 2, endpoint `unknown` | `false` | Positive | 1 |
| Lost-reply retry | `inconclusive`, revision 2, endpoint `unknown` | `true` | 0 | 1 |
| Revoked | `rejected`, `unavailable` | — | — | — |

`spent` records the original turn's cost for this request and revision. It is never cumulative. `charged` counts fresh work on this call and is zero on replay.

Each binding saves the previous revision served for that request ID. `retracts_revision` is `null` on first exposure, even if the incident already has a later revision. Every same-revision replay repeats the saved value across restarts. A subsequent correction replaces that value. This provides no full invalidation history or guarantee that clients several revisions behind will see their particular revision retracted. Discard older incident results when a newer revision arrives.

Clients must inspect `review_state` and follow `next_intent` with a fresh request ID until it is `null`. A `CHECK` with `status` equal to `complete` and `review_state` equal to `ENDPOINT_REVIEW_REQUIRED` still requires `CHALLENGE`. The endpoint remains unresolved.

Expect exit code 0 and one JSON output line per agent input line. A JSON rejection is an application response, not a transport failure.

Run the automated checks separately.

```powershell
python -B -S -m unittest -v test_cfa_resume
```

## What persists and what remains limited

Process-local `Dialogue` loses its cache on exit. SQLite preserves request-to-intent bindings, observations and a revision journal. Each turn reconstructs dialogue from that bounded journal. The default lifetime capacity is 1,024 distinct request IDs. Publishing clears observations and the journal while retaining bindings.

Only committed turns survive. A crash before commit can repeat probe reads, so execution is not exactly once.

## Trust and freshness

- Only the trusted host initializes, publishes or revokes. Keep the database and its path away from the model.
- Use one incident per file. Never reuse paths. A missing file returns `unavailable` without re-creation.
- Trust requires intact local storage and unchanged fixtures and code. There is no access control, tamper protection or rollback protection.
- No freshness check occurs unless the host publishes or revokes. Clients must track the latest revision by `case_id`, honor revocation and never treat unacknowledged responses as current.

This demonstration grants no production authorization and establishes no advantage over runtime platforms.