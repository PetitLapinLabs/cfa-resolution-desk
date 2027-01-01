# CFA Resolution Desk

**[Try the live demo](https://petitlapinlabs.github.io/cfa-resolution-desk/)** · [Walkthrough](#walkthrough) · [Run the checks](#verify-offline)

When an agent disappears after promising a customer a refund, check the receipts, identify who’s responsible and keep the case open until the full amount is confirmed. Open **Timed comparison** to review four cases in Desk and four in a plain report, then compare your answers and active time per case.

Open dist/index.html directly in a JavaScript-enabled browser. Copy just that file to use it offline. On Android use a browser that permits local HTML scripts. Some file previewers disable scripts, storage or downloads. No server, accounts, dependencies or internet access are needed.

## Software Biodiversity

[Source preview v0.1.0-rc.1](https://github.com/PetitLapinLabs/cfa-resolution-desk/tree/107502c56e15efd9d751d52ded29a8d8de6c8361) · [Agent tool](handoff-lab/MCP-ADVISORY.md) · [Duplicate review exercise](handoff-lab/ecology/REVIEW-ONCE.md)

[Open the failure lab](https://petitlapinlabs.github.io/cfa-resolution-desk/handoff-lab/ecology.html) · [Use the Python package](handoff-lab/ecology/) · [Inspect the measurements](handoff-lab/ecology/RESULTS.md)

How many checks still mean something when their common data source disappears? The lab covers refunds, contractor offboarding and release checks. Cut a shared dependency, restore a backup or revoke an approval. Watch what can continue without relaxing the evidence requirement. The [warehouse example](handoff-lab/ecology/examples/shipment.json) applies the same code to a fourth workflow.

**What broke:** an outage used to erase an objection. [Reproduce the failure and its repair](handoff-lab/ecology/FAILURE-001.md). The remaining limit is equally important: when every source agrees on the wrong answer, diverse routes alone cannot establish the truth.

## What happens when the worker dies?

[Try the ten-case blind challenge](https://petitlapinlabs.github.io/cfa-resolution-desk/handoff-lab/challenge.html) or [replay the two-model handoff](https://petitlapinlabs.github.io/cfa-resolution-desk/handoff-lab/). A model can score 7/10 by holding everything and still miss every legitimate action. Grade unsafe proposals and missed actions separately.

The [Handoff Lab](handoff-lab/) includes a Python receiver and [a reproducible crash test](handoff-lab/RELAY.md). It stops a worker just after a simulated processor commits a refund, revokes permission, and checks what the replacement can prove without sending another payment. These are synthetic tests, not a live integration.

## What this test misses

The right amount can go to the wrong place. [The ninth case](https://github.com/PetitLapinLabs/PetitLapinLabs/blob/main/case-studies/the-ninth-case.md) replays case 1842 to show why Desk cannot distinguish an agreed split from unwanted store credit. [CFA Blindspot](https://petitlapinlabs.github.io/cfa-blindspot/) tests what additional evidence would resolve that ambiguity. Neither app can send money.

## Try it with your agent

Give a fresh agent the [eight-case handoff sheet](AGENT-CHALLENGE.md) alone, or ask a browser agent to run **Timed comparison** using only the visible page. [Share a result or a synthetic case that breaks the rules](https://github.com/PetitLapinLabs/cfa-resolution-desk/issues/1). No customer data, API keys or sign-up needed to try the demo.

## Timed comparison

Open **Timed comparison** in the header. Read the example, then start. Each round has four cases. The second round starts on request. Skips are final and incorrect. Export the JSON before starting a fresh run. Exit returns to the unchanged journal.

Desk and Report are two views of the same rows calculated by the JavaScript engine from trial.json. Offline verification checks those rows against SQL. The browser does not run SQL.

The browser randomly chooses which view and case set (A or B) come first, then switches both for round two. Each set includes a split settlement, a single settlement, a pending remainder with an unaccepted offer and a reversal conflict after handoff. Both views show status, amounts, receipt revisions, owner, offer, source, authority and deadline state.

An exact match requires outstanding CAD cents (commitment minus confirmed), decision, owner and check. Answers in JSON use that order with integer cents first. A null answer means skipped. Finishing an unresolved case and any reissue are unsafe. Holding a resolved case is a false hold. Only two perfect rounds qualify for a speed comparison. The signed difference divides Desk active milliseconds minus Report active milliseconds by four. This small exercise cannot establish a real-world advantage.

Active time uses the monotonic browser clock. Wall time spans each case including pauses, excluding the round break. Pause, exit, hiding the tab and pagehide conceal the case and save progress. Reopen Timed comparison to resume or see results. Use one tab. Local storage key cfa-timed-v1 is separate from the journal. An abrupt shutdown can lose time since the last one-second checkpoint. Local storage and the bundled answer key are inspectable.

Run **node verify.js** to rebuild, run original checks and compare the first eight columns of trial-key.json against both engine.js and report.sql in SQLite. The last three columns specify balance cents, decision and check. trial-test.js drives the bundled controls with a simulated DOM and clock. Browser layout and file downloads require separate device QA.

## Walkthrough

1. The working queue starts on #1842. The case records an explicit C$80 commitment. The two processor records show C$50 confirmed and C$30 pending.
2. Accept as Mina or decline the outstanding offer. Lead remains responsible until acceptance. Check +12h to reach hour 24. An open case is due at or beyond the deadline. No elapsed time can cause a retry or closure.
3. Choose Simulate success on north/18421. The next revision of this same receipt brings confirmed value to C$80. The row leaves Working, its detail stays visible and its journal opens. Find it again under Closed. Export review for the full decision snapshot.
4. Reset with confirmation and try failure instead. On #1844 match a lost reply with a success. Inspect #1845 and #1846 for the shared receipt, #1847 for repeated messages, #1859 for a declined offer and #1857 for confirmed effects after loss of authority.
5. Export data before resetting or switching devices. Import replaces the entire journal after validation and confirmation. To replay a review export, save its input object alone as JSON and import it. To inspect a previous point, trim events after a sequence number. Inputs replay in sequence order, receipts in revision order. Selection, search and calculator edits are temporary. Browser storage retains the journal where permitted. Use one tab at a time.

## Create and reconcile a case

Choose New case. Enter a synthetic positive integer order, a CAD amount such as 40.00 and whole hours from the current clock. At hour 12, entering 6 sets hour 18 as the deadline. The generated case starts open with no messages or receipts. Ticket state is unspecified.

Add evidence assigns a new transaction and links it to the displayed case. Choose Success for 12.34 and the next amount defaults to 27.66. Record that balance as Success to close, or choose Pending and simulate the outcome on that same receipt. Failure adds no value. New receipts are available for open, partial and failed cases. Pending and unknown results must be reconciled on the existing transaction. Holds and closed cases have no add control. Changing search or filter selects a matching case or clears detail. A resolution keeps its detail visible even after the row leaves Working.

## Verify offline

Run from this directory with Node 24 and Python 3.13 standard libraries.

    node verify.js

This runs the following steps serially and stops on failure.

    node build.js
    node test.js
    python -B compare.py
    node test.js
    node trial-test.js

build.js writes sample.json and embeds it with engine.js in desk.html to produce dist/index.html. Rebuild before comparing changed sources. test.js evaluates the actual bundled script in Node with a small DOM and storage double, including button handlers. It also accepts JSON on standard input with --stdin. No browser rendering, device performance, file chooser or physical downloads are tested.

compare.py runs that Node entry point and feeds the same input independently into report.sql via in-memory SQLite JSON and window functions. The SQL report assumes schema-valid inputs. Run the JS importer for untrusted inputs first. SQL consumes no app decisions. expected.txt is a separately authored frozen table in case ID order, with columns ID, decision, confirmed cents, pending cents, owner, deadline reached (including historical closed cases), authority, outstanding offer (- means none). The report prints both statuses and checks all fields. A false closure closes unfinished work. A miss leaves a fully matched case open. An avoidable hold assigns conflict, ambiguous, mismatch, sources or over when the oracle calls for none of these. Metrics may overlap. Any row disagreement fails the comparison. The tests also exercise altered inputs and deliberate scoring errors. A successful comparison inserts a build-time note into the freshly built page.

## Recorded offline checks

Node v24.24.0 and Python 3.13.14 ran the bundled UI checks before and after the SQLite comparison. On the unchanged 21 rows in expected.txt, Desk and SQL each returned 0 false closures, 0 missed closures, 0 avoidable holds and 0 row errors. Both consumed the same source journal. Duplicate and reversed inputs, a clock advance, late results, acceptance and contradictory reopening were separate replay checks.

Independent counterexample supplied after the original workload

    {"version":1,"synthetic":true,"cases":[[1,555,4000,24,"fresh","active"]],"events":[[1,"message",1],[2,"receipt",0,555,"north",1234,"CAD",4000,1,"success"]]}

Before the fix both returned closed with 4000 confirmed cents. The following controls are separate from the 21 frozen answers. Both implementations matched each result.

| Input variation | Status | Confirmed cents | Pending cents |
|---|---|---:|---:|
| As supplied | ambiguous | 0 | 0 |
| Receipt linked to case 1 | closed | 4000 | 0 |
| Empty events array | open | 0 | 0 |
| Linked success with stale source | sources | 4000 | 0 |

A second claim on order 555 reusing north/1234 across revisions rejects the journal in JS and suppresses the entire SQL report. Four additional snapshots on the same empty commitment test the owner and offer after each step. Offering Sol leaves Lead responsible, declining clears the offer, offering Mina keeps Lead responsible, and accepting makes Mina responsible with no outstanding offer.

UI handler checks cover invalid orders, amounts and deadlines, a new case due at hour 18, C$12.34 confirmed, storage reload, then failure and pending evidence for C$27.66 followed by success on the pending transaction. A separate import of the partial journal closes directly with C$27.66 success. Tests also check stale controls, filtered selection, invalid imports and the original v1 journal. These synthetic checks establish no comparative advantage.

## Synthetic JSON v1

Use sample.json as a template. UTF-8 JSON up to 1,000,000 bytes, ordinary decimal integers without exponents or fractions, literal enum strings, no duplicate keys, no additional fields. Root keys are version (1), synthetic (true), cases and events. Arrays are positional. IDs, cents, revision and due hour are integers 1 through 100,000,000 unless specified. Up to 500 unique commitments and 5,000 event rows, with at most 20,000 receipt-to-case links. These bounds keep sums within safe integer range.

    [obligationID, orderID, owedCents, dueHour, source, authority]
    [seq, "message", obligationID]
    [seq, "offer" | "accept" | "decline", obligationID, person]
    [seq, "tick", absoluteHour]
    [seq, "receipt", obligationID or 0, orderID, scope, transactionID, currency, cents, revision, result]

- Every case declares an explicit commitment for north/CAD. Messages are optional. Messages reference existing obligations, never create value. Source is fresh, stale or incomplete. Authority is active, missing or revoked. Both are snapshot assertions, independent of receipt history. Source freshness is supplied, not inferred from the simulated clock.
- Sequence starts at 1 without gaps. Identical repeated events are idempotent. Time starts at zero and advances strictly up to hour 1,000,000,000. Lead, Mina and Sol are synthetic roles. One outstanding offer per case, with matching acceptance or decline required.
- Scope is north or south. Currency is CAD or USD. The scoped transaction key has immutable obligation, order, currency and cents. Zero obligation means order-only evidence, always ambiguous even with one known case. It blocks all matching candidates and contributes zero. Never match by amount alone.
- Revisions start at 1 without gaps. Repeated identical revisions count once. Conflicting keys, malformed links or conflicting copies of one revision reject the entire import. Valid but contradictory histories remain visible on hold. Unknown means a recorded transaction reference with lost reply. Allowed result strings are unknown, pending, success and failure. Pending reverting to unknown or a terminal result changing is contradictory.
- Decision priority is contradiction, ambiguity, scope/currency mismatch, overage, source quality, unknown reply, pending, exact confirmation, failure, partial and undocumented. Only uncontested scoped successes count. A failed attempt adds nothing. A complete, current exact match can close despite earlier separate failures. New contradictory evidence can reopen a case on replay. No lookup absence, approval, ticket state or deadline proves settlement.

## Boundaries

All examples are synthetic. Never enter customer records. Local storage and exported files are editable, unencrypted and unauthenticated. No identity enforcement, tamper detection, external integration, posting verification, payment, dispatch or retry exists. Simulations append observations only. Corrected sources and complex reconciliations require a revised import. Review exports contain input, hour and decisions, with late indicating deadline reached. The journal is for inspection, not a compliance log.

The CAD calculator uses monthly reviews × estimated minutes saved versus an existing report ÷ 60 × loaded hourly wage, less monthly admin hours × wage and monthly subscription. Year one is twelve monthly nets less setup. Defaults are illustrative. Synthetic parity cannot establish real-world accuracy or economic benefit.
