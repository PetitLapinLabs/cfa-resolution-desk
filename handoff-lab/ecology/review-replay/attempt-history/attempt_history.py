"""Read-only, additive attempt-history checks. Python standard library only."""
import argparse
import json
from pathlib import Path

ADVERSE = {"failed", "cancelled", "timed_out", "blocked"}
SCOPE = {"run", "work", "commit", "artifact", "revision", "head"}


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def reject(value):
    raise ValueError("invalid JSON constant")


def loads(text):
    return json.loads(text, object_pairs_hook=unique, parse_constant=reject)


def shape(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ValueError("invalid fields")


def number(n):
    if type(n) is not int or n < 0:
        raise ValueError("invalid count")
    return n


def string(s):
    if type(s) is not str or not s.strip():
        raise ValueError("invalid identifier")
    return s


def array(xs):
    if type(xs) is not list:
        raise ValueError("invalid array")
    return xs


def check(data, native=False):
    errors, adverse, reviewed = set(), set(), set()
    try:
        shape(data, {"owner", "host"})
        owner, host = data["owner"], data["host"]
        shape(owner, {"scope", "attempts", "acknowledged"})
        shape(host, {"before", "after", "attempts", "receipt"})
        scope = owner["scope"]
        for s in (scope, host["before"], host["after"]):
            shape(s, SCOPE)
            for value in s.values():
                string(value)
        if host["before"] != host["after"]:
            errors.add("HEAD_CHANGED")
        if scope != host["before"] or scope != host["after"]:
            errors.add("SCOPE_MISMATCH")

        run = scope["run"]
        inventory = {}
        for i, a in enumerate(array(owner["attempts"]), 1):
            shape(a, {"attempt", "status", "page_count", "job_count"})
            if number(a["attempt"]) != i:
                errors.add("INVENTORY_GAP")
            p, j = number(a["page_count"]), number(a["job_count"])
            if not p and j:
                errors.add("INVALID_INVENTORY")
            inventory[i] = (string(a["status"]), p, j)
        if not inventory:
            errors.add("EMPTY_INVENTORY")

        def status(n, job, state):
            if string(state) in ADVERSE:
                adverse.add((run, n, job))
            elif state != ("completed" if job is None else "success"):
                errors.add("UNKNOWN_STATUS")

        for n, (state, _, job_count) in inventory.items():
            status(n, None, state)
            if state == "blocked" and job_count == 0:
                errors.add("BLOCKED_EMPTY")

        seen = []
        for a in array(host["attempts"]):
            shape(a, {"scope", "attempt", "status", "pages"})
            n = number(a["attempt"])
            seen.append(n)
            if a["scope"] != scope or n not in inventory:
                errors.add("ATTEMPT_SCOPE")
                continue
            state, count, total = inventory[n]
            if a["status"] != state:
                errors.add("STATUS_CONFLICT")
            status(n, None, a["status"])
            indices, jobs = [], []
            for page in array(a["pages"]):
                try:
                    shape(page, {"scope", "attempt", "index", "jobs"})
                    if page["scope"] != scope or number(page["attempt"]) != n:
                        errors.add("PAGE_SCOPE")
                        continue
                    index = number(page["index"])
                    page_jobs = array(page["jobs"])
                except (ValueError, TypeError, KeyError, RecursionError):
                    errors.add("INVALID_SHAPE")
                    continue
                indices.append(index)
                for job in page_jobs:
                    try:
                        shape(job, {"id", "status"})
                        key = string(job["id"])
                        status(n, key, job["status"])
                    except (ValueError, TypeError, KeyError, RecursionError):
                        errors.add("INVALID_SHAPE")
                        continue
                    jobs.append(key)
            if len(indices) != len(set(indices)):
                errors.add("DUPLICATE_PAGE")
            if len(set(jobs)) != len(jobs):
                errors.add("DUPLICATE_JOB")
            if len(jobs) != total:
                errors.add("JOB_COUNT")
            if native:
                complete = len(indices) == count and all(
                    x == i for i, x in enumerate(sorted(indices), 1))
            else:
                complete = len(set(indices)) == count and all(
                    1 <= x <= count for x in indices)
            if not complete:
                errors.add("PAGE_INVENTORY")
        if len(seen) != len(set(seen)):
            errors.add("DUPLICATE_ATTEMPT")
        if set(seen) != set(inventory):
            errors.add("ATTEMPT_GAP")

        def identities(items):
            result = set()
            for item in array(items):
                shape(item, {"run", "attempt", "job"})
                job = item["job"]
                key = (string(item["run"]), number(item["attempt"]),
                       None if job is None else string(job))
                if key in result:
                    errors.add("DUPLICATE_RECEIPT_ID")
                result.add(key)
            return result

        expected = identities(owner["acknowledged"])
        receipt = host["receipt"]
        if receipt is None:
            errors.add("UNKNOWN_RECEIPT")
        else:
            shape(receipt, {"scope", "reviewed"})
            reviewed = identities(receipt["reviewed"])
            if receipt["scope"] != scope or reviewed != expected:
                errors.add("RECEIPT_MISMATCH")
            if not reviewed <= adverse:
                errors.add("UNKNOWN_RECEIPT_ID")
        if adverse - reviewed:
            errors.add("UNREVIEWED_ADVERSE")
        if inventory and inventory[len(inventory)][0] != "completed":
            errors.add("HEAD_NOT_COMPLETED")
    except (ValueError, TypeError, KeyError, RecursionError):
        errors.add("INVALID_SHAPE")
    decision = "ESCALATE" if errors else "NO_NEW_OBJECTION"
    return {"decision": decision, "reasons": sorted(errors),
            "adverse": [list(k) for k in sorted(
                adverse, key=lambda k: (k[0], k[1], k[2] or ""))]}


def demo():
    s = dict(run="r1", work="w1", commit="abc", artifact="sha256:demo",
             revision="v1", head="h1")
    a = dict(attempt=1, status="completed")
    return {"owner": dict(scope=s, attempts=[dict(a, page_count=0, job_count=0)],
                          acknowledged=[]),
            "host": dict(before=s, after=s, attempts=[dict(a, scope=s, pages=[])],
                         receipt=dict(scope=s, reviewed=[]))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--input", type=Path)
    args = parser.parse_args()
    try:
        data = demo() if args.demo else loads(args.input.read_text(encoding="utf-8"))
        result = check(data)
    except (OSError, ValueError, RecursionError):
        result = dict(decision="ESCALATE", reasons=["INVALID_INPUT"], adverse=[])
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(int(result["decision"] == "ESCALATE"))
