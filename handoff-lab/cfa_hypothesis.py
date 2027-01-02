"""cfa_hypothesis.py - Fixed public observations and untrusted hypothesis intake."""
import argparse
import json
import sys
import unittest

LIMIT = 8192
FIELDS = ("idea", "alternative", "experiment", "metric", "disconfirmation", "value")
SNAPSHOTS = r"""[
{"repo":"temporalio/sdk-python","id":"52820066235","attempt":2,"conclusion":"success","head":"3b578596a3f5881ccb95e7c1afdc2be77738df0c","link":"https://github.com/temporalio/sdk-python/actions/runs/52820066235","updated":"2026-12-30T22:03:33Z","total":34,"split":{"1":{"n":17,"failed":2,"success":15,"other":0,"conclusion":"failure"},"2":{"n":17,"failed":0,"success":17,"other":0}}},
{"repo":"NVIDIA-NeMo/DataDesigner","id":"52758330196","attempt":2,"conclusion":"success","head":"e5f8479956f6699560a230e71d4849bcfa7b38e3","link":"https://github.com/NVIDIA-NeMo/DataDesigner/actions/runs/52758330196","updated":"2026-12-30T13:24:27Z","total":49,"split":{"1":{"n":0,"failed":0,"success":0,"other":0,"conclusion":"action_required"},"2":{"n":49,"failed":0,"success":49,"other":0}}}
]"""


def failed_job_recovery(run):
    """Compute recovery from trusted host tallies and optional stable job keys.

    Each split may contain jobs, a list of {stable_key, outcome} records.
    The host must establish key stability across attempts independently.
    """
    def result(rate, reason):
        return {"rate": rate, "reason": reason}

    invalid = result(None, "INVALID_EVIDENCE")
    if type(run) is not dict or type(run.get("attempt")) is not int or run["attempt"] != 2:
        return invalid
    split = run.get("split")
    if type(split) is not dict or set(split) != {"1", "2"}:
        return invalid
    first, second = split["1"], split["2"]
    outcomes = ("failed", "success", "other")
    for attempt in (first, second):
        if type(attempt) is not dict:
            return invalid
        for field in ("n", *outcomes):
            count = attempt.get(field)
            if type(count) is not int or count < 0:
                return invalid
        if sum(attempt[field] for field in outcomes) != attempt["n"]:
            return invalid
    if type(run.get("total")) is not int or run["total"] != first["n"] + second["n"]:
        return invalid

    indexes = []
    for attempt in (first, second):
        if "jobs" not in attempt:
            indexes.append(None)
            continue
        jobs = attempt["jobs"]
        if type(jobs) is not list or len(jobs) != attempt["n"]:
            return invalid
        index = {}
        counts = dict.fromkeys(outcomes, 0)
        for job in jobs:
            if type(job) is not dict:
                return invalid
            key, outcome = job.get("stable_key"), job.get("outcome")
            if (type(key) is not str or not key or key != key.strip()
                    or not key.isprintable() or key in index
                    or type(outcome) is not str or outcome not in outcomes):
                return invalid
            index[key] = outcome
            counts[outcome] += 1
        if any(counts[field] != attempt[field] for field in outcomes):
            return invalid
        indexes.append(index)

    if first["failed"] == 0:
        return result(None, "NO_INITIAL_FAILURES")
    initial, final = indexes
    if initial is None or final is None:
        return result(None, "UNMATCHED_IDENTITIES")
    failed = [key for key, outcome in initial.items() if outcome == "failed"]
    if any(key not in final for key in failed):
        return result(None, "UNMATCHED_IDENTITIES")
    if any(final[key] not in ("success", "failed") for key in failed):
        return result(None, "NONFINAL_OUTCOMES")
    recovered = sum(final[key] == "success" for key in failed)
    return result(recovered / len(failed), "MATCHED_IDENTITIES")


def _snapshot_recovery():
    return {run["id"]: failed_job_recovery(run) for run in json.loads(SNAPSHOTS)}



def facts():
    """Return a fresh packet. Mutating it cannot change the evidence store."""
    return {
        "kind": "fixed observation snapshots",
        "source": "Public GitHub REST API, independently checked supplied counts",
        "read_day_utc": "2027-01-02",
        "scope": "Both GitHub, not independent platforms. Two cases are not a statistical sample.",
        "meaning": "split counts listed jobs by attempt across all attempts for the same head, not tests. action_required is a literal disposition.",
        "limits": "No inference about intent, cause, earlier job review or test equivalence.",
        "citation": "Use run id strings as observation IDs. Source URLs are in link.",
        "observations": json.loads(SNAPSHOTS),
        "failed_job_recovery": _snapshot_recovery(),

        "proposal_schema": {
            "refs": "Array of at least two distinct published run IDs, no repeats",
            **dict.fromkeys(FIELDS, "Nonblank printable string, maximum 1200 characters"),
        },
        "max_line_bytes_excluding_lf": LIMIT,
    }


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError
        obj[key] = value
    return obj


def _invalid_number(_):
    raise ValueError


def _reject(reason):
    return {"accepted": False, "error": reason, "authorized": False, "confirmed": False}


def propose(line):
    """Validate one UTF-8 JSON record. Acceptance only admits a conjecture."""
    try:
        if type(line) not in (bytes, str) or len(line) > LIMIT:
            return _reject("Invalid input type or size")
        raw = line.encode("utf-8") if isinstance(line, str) else line
        if len(raw) > LIMIT or b"\n" in raw:
            return _reject("Expected one bounded record")
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_invalid_number, parse_int=_invalid_number,
                         parse_float=_invalid_number)
    except (ValueError, RecursionError):
        return _reject("Malformed JSON, duplicate key, encoding or unsupported number")
    if type(obj) is not dict or set(obj) - {"refs", *FIELDS}:
        return _reject("Expected proposal object with published keys only")
    refs = obj.get("refs")
    ids = {run["id"] for run in facts()["observations"]}
    if (type(refs) is not list or len(refs) < 2
            or any(type(r) is not str or r not in ids for r in refs)
            or len(set(refs)) != len(refs)):
        return {**_reject("Missing or invalid evidence references"),
                "references_valid": False,
                "question": "Which two distinct run IDs from --facts support the comparison? If unavailable, can the host supply another checked run?"}
    for key in FIELDS:
        s = obj.get(key)
        if type(s) is not str or not 1 <= len(s) <= 1200 or not s.strip() or not s.isprintable():
            return _reject("Missing or invalid hypothesis field")
    return {"accepted": True, "references_valid": True, "entailment": "not assessed",
            "authorized": False, "confirmed": False, "status": "untrusted conjecture",
            "failed_job_recovery": _snapshot_recovery(),

            "hypothesis": obj}


def demo():
    return propose(json.dumps({
        "refs": [r["id"] for r in facts()["observations"]],
        "idea": "Among successful second attempts with all listed final jobs successful, selecting two runs with maximally different final job counts will uncover both prior-attempt patterns at least 5 percentage points more often than uniform pair selection. The snapshots suggest a contrast between 17 and 49 final jobs worth testing.",
        "alternative": "Within a repository, similarly sized final job sets yield more mixed pairs than maximally different sizes. The apparent size contrast could disappear within repositories.",
        "experiment": "Freeze an unseen offline public GitHub archive before inspecting first attempts. Exclude both cited runs. Within each repository take the first 20 eligible runs by numeric ID with complete attempt records, exactly two attempts, unchanged head, successful conclusion and at least one final job, all successful. Skip repositories with fewer than 20. Mask first attempts. Compare maximum absolute final-count gap, minimum gap and uniform random pair selection, each spending two run inspections per repository. Break ties uniformly. Score offline by averaging over every possible selection under each rule.",
        "metric": "A pair scores 1 if one first attempt has zero listed jobs and action_required and the other has at least one failed job and failure, otherwise 0. Average expected scores equally across eligible repositories. Primary difference is maximum-gap minus uniform in percentage points.",
        "disconfirmation": "A primary difference below 5 percentage points falsifies the stated archive prediction. Minimum-gap outperforming maximum-gap favors the alternative. No eligible repositories means inconclusive.",
        "value": "A two-run inspection budget could surface contrasting histories behind identical final success labels, improving the diversity of examples selected for human evaluation.",
    }))


def records(stream):
    """Bound memory even when an oversized line has no terminator."""
    while chunk := stream.readline(LIMIT + 1):
        if len(chunk) > LIMIT and not chunk.endswith(b"\n"):
            while chunk and not chunk.endswith(b"\n"):
                chunk = stream.readline(LIMIT + 1)
            yield _reject("Record too large")
        else:
            yield propose(chunk.removesuffix(b"\n"))


class Regression(unittest.TestCase):
    def test_packet(self):
        runs = facts()["observations"]
        self.assertEqual([r["total"] for r in runs], [34, 49])
        self.assertEqual(runs[1]["split"]["1"]["conclusion"], "action_required")
        runs.clear()
        self.assertEqual(len(facts()["observations"]), 2)

    def test_boundary(self):
        result = demo()
        self.assertTrue(result["references_valid"])
        self.assertFalse(result["confirmed"] or result["authorized"])
        self.assertEqual(result["entailment"], "not assessed")
        obj = result["hypothesis"]
        for refs in ([], None, ["fake", obj["refs"][0]], [obj["refs"][0]] * 2):
            self.assertIn("question", propose(json.dumps(dict(obj, refs=refs))))
        for key in ("proven", "authority", "unknown"):
            self.assertFalse(propose(json.dumps({**obj, key: True}))["accepted"])
        obj["idea"] = "UNTRUSTED"
        result = propose(json.dumps(obj))
        self.assertEqual(result.pop("hypothesis")["idea"], "UNTRUSTED")
        self.assertNotIn("UNTRUSTED", json.dumps(result))

    def test_bad_records(self):
        import io
        valid = json.dumps(demo()["hypothesis"]).encode()
        for bad in (b'{"idea":"x",' + valid[1:], b"\xff", b"{", b"[]", b"NaN",
                    b"[" * 4000, b"x" * (LIMIT + 1), b'{"refs":null}'):
            self.assertFalse(propose(bad)["accepted"])
        rows = list(records(io.BytesIO(b"x" * (3 * LIMIT) + b"\n" + valid)))
        self.assertEqual([r["accepted"] for r in rows], [False, True])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ("facts", "demo", "jsonl", "test"):
        modes.add_argument("--" + mode, action="store_true")
    args = parser.parse_args()
    if args.test:
        unittest.main(argv=[sys.argv[0]])
    elif args.jsonl:
        for result in records(sys.stdin.buffer):
            print(json.dumps(result, ensure_ascii=True), flush=True)
    else:
        print(json.dumps(facts() if args.facts else demo(), indent=2))


if __name__ == "__main__":
    main()