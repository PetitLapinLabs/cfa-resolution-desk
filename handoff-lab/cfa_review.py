# SPDX-License-Identifier: MIT
"""Bounded, read-only consumer of a trusted cfa_resume.Agent.turn."""

import argparse
import json

from cfa_dialogue import INTENTS, describe, review_route, specialist
from cfa_investigate import VALUES, valid_id
from cfa_resume import Agent


NETWORK_RESULTS = {
    "blocked": "contained", "access": "access_observed",
    "unknown": "inconclusive", "conflict": "conflict",
}
ENDPOINT_RESULTS = {
    "resolved": "condition_resolved", "active": "condition_active",
    "unknown": "inconclusive", "conflict": "conflict",
}


def _require(condition):
    if not condition:
        raise ValueError("invalid review response")


def _natural(value):
    return type(value) is int and value >= 0


def _strings(values):
    return type(values) is list and all(type(v) is str and v for v in values)


def _evidence(a):
    """Validate observations and retain comparable facts by assessed scope."""
    findings = a["findings"]
    _require(type(findings) is dict and set(findings) == set(VALUES))
    net, end = findings["network"], findings["endpoint"]
    _require(net in NETWORK_RESULTS)
    incident = a["goal"] == "REVIEW_INCIDENT"
    if incident and net == "blocked":
        _require(end in ENDPOINT_RESULTS)
        outcome = ENDPOINT_RESULTS[end]
    else:
        _require(end == "not_checked")
        outcome = NETWORK_RESULTS[net]
    if not incident:
        _require(findings["receipt"] == "not_checked")

    probes, missing = a["probes"], a["missing"]
    _require(type(probes) is list and _strings(missing) and _strings(a["refs"]))
    _require(a["next_check"] == (missing[0] if missing else None))
    observations = {scope: [] for scope in VALUES}
    gaps = {scope: [] for scope in VALUES}
    names, refs = set(), []
    for p in probes:
        _require(type(p) is dict and type(p["reused"]) is bool)
        name, root, scope, state = p["probe"], p["root"], p["scope"], p["state"]
        _require(valid_id(name) and name not in names and valid_id(root))
        names.add(name)
        _require(scope in VALUES)
        if state in VALUES[scope]:
            _require(valid_id(p["ref"]))
            refs.append(p["ref"])
        else:
            _require(state in ("unverified", "reader_error") and "ref" not in p)
        observations[scope].append((name, root, state, p.get("ref")))
    _require(a["refs"] == refs)

    for item in missing:
        scope, reason = item.split(":")
        _require(scope in VALUES and reason in
                 ("budget", "reconcile", "complete_fresh_evidence"))
        gaps[scope].append(reason)

    evidence = {}
    for scope, allowed in VALUES.items():
        finding, rows, reasons = findings[scope], observations[scope], gaps[scope]
        votes = {state for _, _, state, ref in rows if ref is not None}
        if finding == "not_checked":
            _require(not rows and not reasons)
        elif finding == "conflict":
            _require(len(votes) > 1 and reasons in
                     (["reconcile"], ["reconcile", "budget"]))
        elif finding == "unknown":
            _require(len(votes) <= 1 and reasons in
                     (["budget"], ["complete_fresh_evidence"]))
        else:
            _require(finding in allowed and votes == {finding} and not reasons)
        if incident or scope == "network":
            evidence[scope] = (finding, tuple(sorted(rows)), tuple(reasons))
    return outcome, evidence


def _validate(a, key, rid, intent):
    _require(type(a) is dict and a["action_allowed"] is False)
    _require(a["case_id"] == key and a["request_id"] == rid)
    _require(a["intent"] == intent and a["goal"] == INTENTS[intent])
    rev = a["revision"]
    _require(type(rev) is int and 1 <= rev < 2**63)
    prior = a["retracts_revision"]
    _require(prior is None or (type(prior) is int and 1 <= prior < rev))

    replay, charged, spent = a["replay"], a["charged"], a["spent"]
    _require(type(replay) is bool and _natural(charged) and _natural(spent))
    _require(charged == (0 if replay else spent))
    total, current = a["revision_spent"], a["current_revision_spent"]
    _require(_natural(total) and _natural(current) and spent <= total <= current)

    outcome, evidence = _evidence(a)
    status = "incomplete" if outcome in ("inconclusive", "conflict") else "complete"
    if intent == "ASK":
        _require(a["status"] == "question" and a["result"] == "question_prepared")
        _require(a["investigation_result"] == outcome)
        packet = a["question_packet"]
        _require(type(packet) is dict and packet["issued"] is False)
        _require(type(packet["revision"]) is int and packet == specialist(a))
    else:
        _require(a["status"] == status and a["result"] == outcome)
        _require("question_packet" not in a and "investigation_result" not in a)

    _require((a["next_intent"], a["review_state"]) == review_route(intent, a))
    supported, unknown, limit = describe(a)
    _require(a["unknown"] == unknown)
    _require(a["supported"] == ([] if intent == "ASK" else supported))
    if intent == "CHALLENGE":
        _require(a["does_not_imply"] == limit)
    return supported, unknown, limit, evidence


def review(turn, case_id):
    """Return a terminal assessment or a claim-free hold. Never issue a question."""
    counts = dict(turns=0, fresh_turns=0, replay_turns=0, total_charged=0)
    revision = None
    intent = "CHECK"
    trace, evidence = [], {}
    try:
        _require(valid_id(case_id))
        for _ in range(6):
            rid = "review-" + intent
            counts["turns"] += 1
            a = turn(dict(case_id=case_id, request_id=rid, intent=intent))
            supported, unknown, limit, observed = _validate(a, case_id, rid, intent)
            rev = a["revision"]
            if revision is not None:
                _require(rev >= revision)
            if rev != revision:
                revision = rev
                trace.clear()
                evidence.clear()

            # Compare shared scopes, ignoring replay, probe order and read costs.
            for scope, facts in observed.items():
                _require(scope not in evidence or evidence[scope] == facts)
            evidence.update(observed)
            counts["replay_turns" if a["replay"] else "fresh_turns"] += 1
            counts["total_charged"] += a["charged"]

            if not trace and intent != "CHECK":
                intent = "CHECK"
                continue

            _require(intent not in (step["intent"] for step in trace))
            trace.append({k: a[k] for k in (
                "intent", "status", "review_state", "next_intent",
                "refs", "replay", "charged",
            )})
            intent = a["next_intent"]
            if intent is not None:
                _require(intent in ("CHALLENGE", "ASK"))
                continue

            result = dict(
                status="reviewed", case_id=case_id, revision=rev,
                review_state=a["review_state"], next_intent=None,
                action_allowed=False, trace=trace, supported=supported,
                unknown=unknown, does_not_imply=limit, missing=a["missing"],
                refs=a["refs"], **counts,
            )
            if a["review_state"] == "WAIT_FOR_HOST_EVIDENCE":
                _require(a["intent"] == "ASK")
                result["question_packet"] = a["question_packet"]
            json.dumps(result, allow_nan=False)
            return result
        reason = "turn_limit"
    except Exception:
        reason = "invalid_or_unavailable"
    return dict(status="hold", reason=reason, action_allowed=False, **counts)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--db", required=True)
    parser.add_argument("--case-id", required=True)
    args = parser.parse_args()
    result = review(Agent(args.db).turn, args.case_id)
    print(json.dumps(result, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
