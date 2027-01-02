"""cfa_dialogue.py — read-only dialogue over trusted synthetic investigations.

Run with --jsonl for bounded requests or --export for offline viewer data.
Only the trusted host may publish revisions. All state is process-local.
The offline console replays recorded calls; it does not query a live model.
"""

import argparse
import json
import sys
from threading import RLock

from cfa_investigate import (
    Case, Investigator, builtin_cases, reject, unique_object, valid_id,
)

INTENTS = {
    "CHECK": "VERIFY_CONTAINMENT",
    "CHALLENGE": "REVIEW_INCIDENT",
    "ASK": "REVIEW_INCIDENT",
}

QUESTIONS = {
    "network": (
        "Does fresh, complete network evidence show blocked access or actual access?",
        ["blocked", "access", "unknown", "conflict"],
        "Observed access contradicts containment.",
        "Endpoint conclusions require verified network containment.",
    ),
    "endpoint": (
        "Does fresh, complete endpoint evidence show the condition resolved or active?",
        ["resolved", "active", "unknown", "conflict"],
        "An active observation contradicts resolution.",
        "Network containment alone cannot establish endpoint resolution.",
    ),
    "receipt": (
        "Does the controller record show acceptance or failure?",
        ["accepted", "failed", "unknown", "conflict"],
        "A failure contradicts acceptance.",
        "A receipt describes controller status only.",
    ),
}


def describe(answer):
    findings = answer["findings"]
    net, end = findings["network"], findings["endpoint"]
    supported, unknown = [], []
    if net == "blocked":
        supported.append("Network access was blocked within the observed scope.")
    elif net == "access":
        supported.append("Network access was observed.")
    elif net == "conflict":
        unknown.append("Network observations disagree. Containment is unresolved.")
    else:
        unknown.append("Network containment is unverified.")

    if end == "resolved":
        supported.append("The observed endpoint condition was resolved.")
    elif end == "active":
        supported.append("The observed endpoint condition remained active.")
    elif end == "conflict":
        unknown.append("Endpoint observations disagree.")
    elif end == "unknown":
        unknown.append("Endpoint coverage is insufficient to establish resolution.")
    elif net != "blocked":
        unknown.append("Endpoint status was not assessed because containment is unverified.")
    else:
        unknown.append("Endpoint status is outside this containment check.")

    for item in answer["missing"]:
        scope, reason = item.split(":")
        if reason == "budget":
            unknown.append(f"The probe budget ran out during the {scope} assessment.")
        elif scope == "receipt":
            unknown.append("Controller evidence is incomplete or conflicting.")

    if net == "access":
        limit = "Observed access contradicts containment. Endpoint status remains unknown."
    elif net != "blocked":
        limit = "Neither containment nor endpoint resolution is established."
    elif end == "resolved":
        limit = "Resolution applies only to the observed condition. Overall safety is unknown."
    elif end == "active":
        limit = "Containment has not resolved the observed endpoint condition."
    else:
        limit = "Blocked network access does not establish endpoint resolution."
    return supported, unknown, limit


def specialist(answer):
    missing = answer["missing"]
    findings = answer["findings"]
    gaps = dict(item.split(":") for item in missing)
    if answer["goal"] == "VERIFY_CONTAINMENT":
        scope = "network"
    elif findings["network"] == "access":
        scope = "network"
    elif findings["endpoint"] == "active":
        scope = "endpoint"
    elif missing:
        scope = next(iter(gaps))
    elif findings["endpoint"] == "not_checked":
        scope = "network"
    else:
        scope = "endpoint"

    reason = gaps.get(scope, "independent_confirmation")
    observed = findings[scope]
    allowed = list(QUESTIONS[scope][1])
    context = "For this case and revision, "

    if scope == "network":
        question = context + (
            "do fresh, complete independent network records show blocked "
            "access or actual access to the observed service?"
        )
        falsifier = "Verified access to that service at this revision disproves containment."
    elif scope == "endpoint":
        question = context + (
            "does trusted, fresh per-host evidence independent of the original "
            "collector show the monitored condition active or resolved?"
            if observed == "unknown" else
            "does trusted, fresh independent per-host evidence show the "
            "monitored condition active or resolved?"
        )
        falsifier = "Verified activity on an affected host at this revision disproves resolution."
    else:
        question = context + (
            "does an independent controller audit record show acceptance "
            "or failure of the same request?"
        )
        falsifier = "Verified failure of that request disproves acceptance."

    if reason == "budget":
        why = f"The probe budget ran out before further {scope} evidence could be collected."
    elif reason == "reconcile" or observed == "conflict":
        why = f"The {scope} observations disagree. Independent records must cover the disputed event."
    elif reason == "incomplete" or observed == "unknown":
        why = f"The {scope} evidence is incomplete."
    else:
        why = "No decisive facts are missing. Independent verification is optional."

    if observed in ("access", "active"):
        event = "access" if observed == "access" else "activity"
        falsifier = (
            f"Only evidence that the recorded {event} was misattributed "
            "or invalid can overturn it. Later silence cannot."
        )
        why += f" The recorded {event} remains evidence for this revision."
    elif scope == "endpoint" and observed == "unknown":
        why += " A network block cannot establish endpoint resolution."

    return {
        "case_id": answer["case_id"], "revision": answer["revision"],
        "scope": scope, "reason": reason, "question": question,
        "allowed_answer": {"type": "enum", "values": allowed},
        "falsifier": falsifier, "why": why,
        "refs": [p["ref"] for p in answer["probes"]
                 if p["scope"] == scope and "ref" in p],
        "missing": list(missing), "issued": False,
    }

def review_route(intent, answer):
    """Recommend one read-only turn using this revision's findings."""
    findings = answer["findings"]
    network, endpoint = findings["network"], findings["endpoint"]
    if network == "access":
        return None, "REFER_OBSERVED_ACCESS"
    if network == "blocked":
        if intent == "CHECK":
            return "CHALLENGE", "ENDPOINT_REVIEW_REQUIRED"
        if endpoint == "active":
            return None, "REFER_ACTIVE_ENDPOINT"
        if endpoint == "resolved":
            return None, "RESOLVED_IN_SCOPE"
    if intent == "ASK":
        return None, "WAIT_FOR_HOST_EVIDENCE"
    return "ASK", "QUESTION_NEEDED"



class Dialogue:
    """One owner-controlled session. Only turn is model-facing."""

    def __init__(self, cases=None, cache_limit=1024):
        self._agent = Investigator(builtin_cases() if cases is None else cases, cache_limit)
        self._lock = RLock()
        self._bindings, self._revisions, self._totals = {}, {}, {}
        self._limit = cache_limit

    def publish(self, case_id, case):
        """Trusted owner only. The investigator enforces revision ordering."""
        with self._lock:
            self._agent.publish(case_id, case)
            self._totals.pop(case_id, None)

    def revoke(self, case_id):
        with self._lock:
            self._agent.revoke(case_id)

    def turn(self, obj):
        if type(obj) is not dict or set(obj) != {"case_id", "request_id", "intent"}:
            return reject("invalid_request")
        key, rid, intent = obj["case_id"], obj["request_id"], obj["intent"]
        if not valid_id(key) or not valid_id(rid) or type(intent) is not str:
            return reject("invalid_request")
        if intent not in INTENTS:
            return reject("unsupported_intent")

        with self._lock:
            binding = (key, intent)
            if rid in self._bindings:
                if self._bindings[rid] != binding:
                    return reject("request_id_reused")
            elif len(self._bindings) >= self._limit:
                return reject("request_capacity")

            answer = self._agent.investigate(key, rid, INTENTS[intent])
            if answer["status"] == "rejected":
                if answer["result"] == "investigation_error":
                    self._bindings[rid] = binding
                return answer

            self._bindings[rid] = binding
            previous = self._revisions.get(rid)
            revision = answer["revision"]
            replay = previous == revision
            self._revisions[rid] = revision
            total = max(self._totals.get(key, 0), answer["revision_spent"])
            self._totals[key] = total
            supported, unknown, limit = describe(answer)
            packet = specialist(answer)
            answer.update(
                intent=intent, replay=replay,
                retracts_revision=previous if previous is not None and not replay else None,
                charged=0 if replay else answer["spent"],
                current_revision_spent=total,
                refs=[p["ref"] for p in answer["probes"] if "ref" in p],
                supported=supported, unknown=unknown,
                disconfirmation=packet["falsifier"],
                next_question=packet["question"], action_allowed=False,
            )
            if intent == "CHALLENGE":
                answer["does_not_imply"] = limit
            elif intent == "ASK":
                answer["question_packet"] = packet
                answer["investigation_result"] = answer["result"]
                answer["result"] = "question_prepared"
                answer["status"] = "question"
                answer["supported"] = []
            answer["next_intent"], answer["review_state"] = review_route(intent, answer)

            return answer


def request(dialogue, line):
    try:
        if type(line) is not bytes or len(line) > 4096:
            return reject("invalid_request")
        obj = json.loads(line.decode("utf-8"), object_pairs_hook=unique_object)
        return dialogue.turn(obj)
    except (ValueError, TypeError, RecursionError, UnicodeError):
        return reject("invalid_request")


def export():
    cases = builtin_cases()

    def sequence(dialogue, key):
        return [dialogue.turn({"case_id": key, "request_id": key + "-" + intent,
                               "intent": intent}) for intent in INTENTS]

    rows = []
    for key, case in cases.items():
        dialogue = Dialogue({key: case})
        rows.append({"id": key, "title": key.capitalize(),
                     "turns": sequence(dialogue, key)})

    dialogue = Dialogue({"verified": cases["verified"]})
    before = sequence(dialogue, "verified")
    silent = cases["silent"]
    dialogue.publish("verified", Case(2, silent.budget, silent.probes))
    after = sequence(dialogue, "verified")
    return {"cases": rows, "correction": {
        "id": "verified", "title": "Endpoint coverage lost",
        "turns": before + after,
    }}


def review(case_id):
    """Follow one local review to a validated terminal turn."""
    session = Dialogue()
    trace, seen = [], set()
    intent = 'CHECK'
    while intent is not None:
        if type(intent) is not str or intent not in INTENTS or intent in seen or len(trace) >= 3:
            raise ValueError('invalid or repeated review intent')
        seen.add(intent)
        obj = {'case_id': case_id, 'request_id': case_id + '-' + intent, 'intent': intent}
        turn = session.turn(obj)
        if type(turn) is not dict or turn.get('status') in ('rejected', 'error', 'failed'):
            raise ValueError('review turn rejected or failed')
        status, result = turn['status'], turn['result']
        charged, refs = turn['charged'], turn['refs']
        if (turn['case_id'] != case_id or turn['intent'] != intent or
                turn['action_allowed'] is not False or turn['replay'] is not False or
                type(status) is not str or not status or type(result) is not str or
                not result or result in ('error', 'investigation_error') or
                type(charged) is not int or charged < 0 or charged != turn['spent'] or
                type(refs) is not list or not all(type(r) is str and r for r in refs) or
                type(turn['revision']) is not int or
                (trace and turn['revision'] != revision)):
            raise ValueError('invalid review turn')
        revision = turn['revision']
        next_intent, state = turn['next_intent'], turn['review_state']
        if (next_intent, state) != review_route(intent, turn):
            raise ValueError('inconsistent review transition')
        if intent == 'ASK':
            packet = turn['question_packet']
            if (status != 'question' or result != 'question_prepared' or
                    turn['investigation_result'] in ('error', 'investigation_error') or
                    packet['issued'] is not False or packet != specialist(turn)):
                raise ValueError('invalid or issued review question')
        elif status == 'question' or 'question_packet' in turn:
            raise ValueError('unexpected review question')
        trace.append({'intent': intent, 'status': status, 'review_state': state,
                      'next_intent': next_intent, 'refs': refs, 'charged': charged})
        intent = next_intent

    supported, unknown, limit = describe(turn)
    summary = {'case_id': case_id, 'revision': revision, 'review_state': state,
               'next_intent': None, 'trace': trace, 'action_allowed': False,
               'total_charged': sum(step['charged'] for step in trace),
               'supported': supported, 'unknown': unknown, 'missing': turn['missing'],
               'does_not_imply': limit}
    if 'question_packet' in turn:
        summary['question_packet'] = packet
    return summary



def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--jsonl", action="store_true")
    modes.add_argument("--export", action="store_true")
    modes.add_argument('--review', choices=tuple(builtin_cases()), help='follow one offline synthetic case to its terminal review state')
    args = parser.parse_args()
    if args.review is not None:
        try:
            output = json.dumps(review(args.review), separators=(',', ':'), allow_nan=False)
        except Exception:
            parser.error('review failed: rejected, malformed or inconsistent turn, invalid transition, or investigation error')
        print(output)
        return
    if args.export:
        print(json.dumps(export(), separators=(",", ":")))
        return

    dialogue = Dialogue()
    stream = sys.stdin.buffer
    while line := stream.readline(4097):
        if len(line) > 4096:
            while line and not line.endswith(b"\n"):
                line = stream.readline(4097)
            answer = reject("invalid_request")
        else:
            answer = request(dialogue, line)
        print(json.dumps(answer, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()