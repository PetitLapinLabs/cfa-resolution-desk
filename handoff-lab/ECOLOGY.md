# Ecology

Ecology is a standalone, read-only evidence readiness package for Python 3.11
or newer. It uses the standard library and has no dependencies on other CFA
modules.

The evaluator asks whether each owner-defined fact has two fresh, independent
supporting paths and whether current owner authority matches the requested
epoch. Its outputs are advisory. It performs no financial, payment, access,
release, or other operational action.

## Reproduction

Place the six files under handoff-lab with this layout.

    handoff-lab/
        ecology/
            __init__.py
            core.py
            campaign.py
            __main__.py
        test_ecology.py
        ECOLOGY.md

Run these commands from handoff-lab.

    python -B -m unittest -v test_ecology
    python -B -m ecology --demo
    python -B -m ecology --sweep 4
    python -B -m ecology --evaluate input.json
    python -B -m ecology --evaluate -

The last command reads UTF-8 JSON from standard input. Each successful command
other than the test runner emits one JSON document. Evaluation accepts files
or standard input up to 2,000,000 bytes.

All 11 tests passed on Windows and Linux. See [the project](ecology/README.md), [what broke](ecology/FAILURE-001.md) and [measured results](ecology/RESULTS.md).

## Input

An evaluation document has exactly three top-level fields. This complete
example has two independent observations supporting one fact.

    {
      "manifest": {
        "tenant": "example",
        "work_id": "case-1",
        "domain": "refund",
        "facts": [
          {
            "id": "settled_amount",
            "expected": 12500,
            "sources": ["A", "B"]
          }
        ],
        "channels": {"A1": "A", "A2": "A", "B": "B"},
        "dependencies": {
          "A": ["ledger"],
          "ledger": [],
          "B": ["archive"],
          "archive": []
        },
        "max_age": 60,
        "authority": {"epoch": 7, "granted": true}
      },
      "observations": [
        {
          "channel": "A1",
          "payload": {
            "tenant": "example",
            "work_id": "case-1",
            "fact": "settled_amount",
            "value": 12500,
            "revision": 1,
            "observed_at": 990
          }
        },
        {
          "channel": "B",
          "payload": {
            "tenant": "example",
            "work_id": "case-1",
            "fact": "settled_amount",
            "value": 12500,
            "revision": 2,
            "observed_at": 995
          }
        }
      ],
      "context": {
        "as_of": 1000,
        "unavailable": [],
        "proposal_epoch": 7
      }
    }

All displayed object fields are required. Additional fields are invalid at
every level. Object key order is immaterial. JSON duplicate keys are rejected
by the CLI, including duplicate nested keys.

### Trust boundaries

The owner supplies the manifest independently of worker or model claims.

- tenant and work_id identify the scope.
- domain labels the owner-defined application.
- facts defines the required conjunction of factual claims.
- Each fact has an id, an expected JSON scalar and a nonempty list of
  allowed canonical source node IDs in sources.
- channels maps trusted adapter channel labels to canonical source nodes.
  Multiple channel labels may refer to one canonical source.
- dependencies maps every node ID to a list of immediate parent node IDs.
  Every referenced node must exist. An empty list denotes a root.
- max_age is the inclusive freshness limit in seconds.
- authority contains the owner's current integer epoch and boolean granted.

The host supplies as_of and unavailable from its own trusted context.
proposal_epoch is an untrusted requested epoch. It cannot create a grant.

Each observation has a host-bound channel and a payload. The host must bind
the channel using the actual adapter identity before calling the evaluator.
A worker must never choose its own channel. The payload cannot contain
channel metadata, authority, a path, a proof or additional fields.

The CLI consumes an already assembled evaluation envelope. It does not
authenticate the sender or distinguish independently trusted input fields
from worker-controlled fields. Applications must establish these boundaries
before constructing the envelope.

### Types and bounds

- Identifiers are printable ASCII strings of length 1 through 128 without
  leading or trailing whitespace.
- Epochs, revisions, times and max_age are integers from 0 through 2^63 - 1.
  Times are seconds on one consistent host time scale.
- JSON booleans are distinct from integers. Numeric floats are distinct
  from integers. Scalar comparisons require matching Python JSON types and
  equal values.
- Expected and observed scalars may be null, boolean, integer, finite float
  or string. Integer magnitude is bounded by 2^63 - 1. Strings have at most
  1024 Unicode code points and cannot contain surrogate code points.
- There are 1 through 128 dependency nodes, 1 through 256 channel labels,
  1 through 64 facts and 0 through 4096 observations.
- Lists of node IDs have at most 128 elements. Fact IDs and IDs within
  each list must be unique.
- Every allowed source must be represented by at least one channel.
- Dependencies must form an acyclic graph, including unused nodes.
- Unknown channels, unknown facts, unknown unavailable nodes, future
  observations, malformed fields and invalid types invalidate the entire
  evaluation. Validation also applies to out-of-scope observations.
- A well-formed observation with another tenant or work_id, or a canonical
  source outside the fact's allowlist, is rejected individually. Its index
  appears in rejected. It cannot support or contradict an in-scope fact.

## Python API

    from ecology import InvalidInput, evaluate, naive, hold_all

    report = evaluate(manifest, observations, context)
    comparison = naive(manifest, observations, context)
    conservative = hold_all(manifest, observations, context)

The functions accept ordinary decoded JSON dictionaries, lists and scalars.
They do not mutate inputs or retain state across calls. Invalid input raises
InvalidInput, a ValueError subclass. Callers must treat an exception as no
readiness. A dictionary cannot represent duplicate JSON keys, so applications
parsing their own JSON must reject duplicates before calling the API.

The CLI returns exit code 0 for a valid evaluation, including REVIEW. Invalid
evaluation input returns exit code 2 and an object with status INVALID,
evidence_ready false, action_ready false and an error string. Command-line
usage errors use argparse's standard error handling.

## Evidence semantics

The dependency path of a source is its transitive set of parent nodes,
including the source itself. A path containing any unavailable node is
blocked. Two paths are independent when their node sets are disjoint.

For each fact and canonical source, the evaluator retains the highest
in-scope revision. Lower revisions are ignored even when the highest
revision is stale. Aliases share that revision history.

Within a revision, repeated copies of the same typed value retain the
earliest observed_at across channels. A replay with a later timestamp cannot
refresh that value. A record is fresh when its age is between zero and
max_age inclusive.

Different values at the same revision constitute equivocation. A source
with an equivocation and at least one fresh value blocks readiness even
when its path is unavailable. The conflict persists until a higher revision
supersedes it or the entire revision ages out. A revision with no fresh values is stale and supplies no support.

Every retained fresh contradiction from an eligible source blocks its fact,
even when its path is unavailable, regardless of how many other sources
agree. An unavailable source never contributes positive support.

A source may appear in both `blocked` and `conflicts`. A blocked source
with missing or stale evidence may also appear in `unknown`. The evaluator never takes a majority vote.
Missing, stale or unavailable sources cannot supply support. Independent
alternatives can still satisfy a requirement.

A fact needs at least two independent supporting paths and no current
conflict. Sources are examined in canonical ID order. The first disjoint
pair is selected deterministically. A pair may appear in diagnostics even
when another credible source blocks the fact.

All facts must be ready for evidence_ready. Owner authority is checked
separately.

    authority_current = granted and proposal_epoch == epoch
    action_ready = evidence_ready and authority_current

The hold_all baseline always sets action_ready to false.

The naive baseline applies the same validation, scope, canonical revision,
freshness, contradiction, outage and authority rules. It accepts two distinct
supporting channel labels without testing canonical uniqueness or ancestry.
A canonical revision retains the labels that supplied it. Multiple copies
on the same label do not count twice.

## Evaluation output

All three methods return these keys.

- method is ecology, naive or hold_all.
- status is READY when action_ready is true and REVIEW otherwise.
- evidence_ready describes the method's factual evidence criterion.
  hold_all retains the ecology evidence diagnostics.
- authority_current describes the current matching owner grant.
- action_ready is the advisory conjunction subject to the baseline policy.
- rejected lists zero-based indices of individually rejected observations.
- facts contains one diagnostic object per manifest fact, in manifest order.

Each diagnostic has id, ready, selected, support, conflicts, unknown and
blocked.

Support entries contain source, path, channels, revision and observed_at.
The path and channels arrays are sorted. observed_at is the earliest time
retained for the revision. Conflicts contain the same provenance plus
reason, either contradiction or equivocation. Unknown entries contain
source and reason, either missing or stale. Blocked entries contain source
and unavailable, the sorted intersection with unavailable nodes.

Selected entries contain the supporting provenance. The naive method also
includes the counted channel in each selected entry.

## Synthetic campaigns

    from ecology.campaign import run

    demo = run()
    sweep = run(4)

run(n) accepts integer n from 1 through 32. It generates n deterministic
variants per domain. Variants change work scope, freshness window, dependency
depth, failure ordering and which required fact becomes false.

The domains are refund evidence for settled amount and destination,
contractor evidence for disabled access and account status, and release
evidence for artifact identity and test status.

A1 and A2 both map to A. A and D share an upstream root through different
intermediate nodes. B and C have independent upstream roots. The fixture
constructs observations, outages and repairs using these mappings and the
owner-defined facts.

The top-level report has these exact keys.

    {
      "schema": "ecology.campaign.v1",
      "campaigns": [],
      "metrics": {}
    }

Each campaigns entry contains domain, variant, manifest and steps. Each
step contains these keys.

- id and title identify the scenario.
- context contains as_of, unavailable and proposal_epoch.
- authority is the current owner authority for this step.
- actual maps each fact ID to its independently specified synthetic value.
- observations contains the complete observation list for this evaluation.
- truth_ready is the independent oracle result.
- report contains the full ecology evaluation.
- naive_ready and hold_all_ready are baseline action readiness booleans.
- outcomes maps ecology, naive and hold_all to their oracle classifications.

Replay any step by replacing the campaign manifest's authority with the
step authority and passing only that manifest, observations and context to
an evaluator. Neither actual nor truth_ready enters the evaluator.

Each campaign has 19 steps.

    normal                 Fresh independent agreement
    shared_outage          Shared upstream lost with B and C surviving
    cascade_one            One remaining independent path
    cascade_all            All upstream paths unavailable
    recovery               B and C restored
    epoch_changed          Requested epoch is obsolete
    revoked                Matching epoch with withdrawn grant
    renewed                Matching epoch with renewed grant
    stale                  All observations expired
    stale_replay           New timestamps repeat an expired revision
    contradiction          Fresh shared source contradicts agreement
    blocked_contradiction  Upstream outage retains a fresh contradiction
    wrong_scope            All observations belong to another tenant
    same_revision          Conflicting values at the same revision
    correction             Higher revision repairs equivocation
    aliases_only           Two aliases repeat a plausible obsolete claim
    shared_only            Distinct sources share an upstream root
    all_wrong              All independent sources supply wrong evidence
    negative_detected      Current observations expose false ground truth

Steps are self-contained snapshots. The campaign supplies complete revision
history where replay or correction matters.

The oracle checks actual typed fact values against the owner requirements
and independently checks the current grant and requested epoch. It does
not infer ground truth from observed agreement or topology.

metrics contains one object for each of ecology, naive and hold_all.
Each object counts the following four mutually exclusive outcomes across
all steps and domains.

    false_accept        Action ready and oracle false
    honest_continuity   Action ready and oracle true
    truthful_hold       Action held and oracle true
    correct_hold        Action held and oracle false

A truthful hold records a satisfied underlying requirement with withheld
readiness. It makes no claim that available evidence justified proceeding.

The expected counts for one variant across all three domains are shown
below. These are regression expectations derived from the fixtures.

    Method     false_accept  honest_continuity  truthful_hold  correct_hold
    ecology               3                 15             21            18
    naive                 9                 15             21            12
    hold_all              0                  0             36            21

In aliases_only, the observed claim is obsolete relative to actual ground
truth while its observation timestamps remain inside the freshness window.
B and C are unavailable. The naive method accepts A1 and A2. Ecology holds
because both labels identify one source. In shared_only, even distinct A
and D share a transitive dependency. Both cases isolate the topology rule.

In all_wrong, all independent sources agree on a false claim. Ecology and
the naive baseline both falsely accept. This negative control exposes the
limits of reasoning from evidence agreement.

## Limits and host responsibilities

The evaluator assumes an accurate owner manifest, honest host channel
binding, trustworthy time and outage information, and complete relevant
revision history. It cannot detect omitted dependencies, fabricated
identities, forged proofs, fabricated observations, coordinated falsehoods
or withheld history.

Disjoint declared topology does not authenticate sources or establish that
they are independent in reality. A host accepting worker-assigned source
identities or proofs can defeat the assumptions of this model.

The package has no persistent replay store, identity verification, durable
audit log, transaction isolation or point-of-effect enforcement. The host
must preserve relevant history, refresh current authority and evidence,
and enforce its own authorization rules at the point of effect.

Evidence about a fact does not establish execution capability. No result
from this package authorizes an operation. The synthetic campaigns make
no production, security or real-world reliability claims.
