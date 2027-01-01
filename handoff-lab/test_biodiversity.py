"""Run with Python 3.8+ and the supplied recovery.py alongside."""
import copy
import itertools
import json
import pathlib
import subprocess
import sys
import tempfile
import traceback

import biodiversity as b
import recovery


def expect(condition, label):
    if not condition:
        raise AssertionError(label)


def cli(*args, data=b"", code=0):
    proc = subprocess.run([sys.executable, str(pathlib.Path(b.__file__).resolve()), *args],
                          input=data, capture_output=True)
    expect(proc.returncode == code, (args, proc.returncode, proc.stderr))
    return json.loads(proc.stderr if code else proc.stdout)


def compare(doc):
    projected = b.project(doc)["cases"]
    count = 0
    expect(len(projected) == len(doc["cases"]), "case count")
    for case, view in zip(doc["cases"], projected):
        primary = recovery.analyze(case)
        expect(len(primary["stages"]) == len(view["stages"]), "stage count")
        for actual, sql in zip(primary["stages"], view["stages"]):
            for k in ("id", "as_of", "confirmed_cents", "pending_cents",
                      "excess_cents", "known_outstanding_cents", "proof_ok"):
                expect(actual[k] == sql[k], (case["id"], actual["id"], k))
            for k in ("conflicts", "wrong_scope"):
                expect(len(actual[k]) == sql[k], k)
            eligible = (actual["proof_ok"] and actual["confirmed_cents"] ==
                        case["commitment"]["promise_cents"] and
                        "PENDING" not in actual["reasons"])
            expect(sql["eligible"] == eligible, ("eligibility", actual))
            expect(sql["eligible"] == (actual["status"] == "CLOSED"),
                   ("supported fixture status", actual))
            count += 1
    return count


def reject(doc):
    try:
        b.project(doc)
    except ValueError:
        return
    raise AssertionError("accepted malformed document")


def first(doc):
    return doc["cases"][0]["stages"][0]


def run():
    fixtures = recovery.fixtures()
    matched = compare(fixtures)
    payload = json.dumps(fixtures).encode()
    expected = b.project(fixtures)
    expect(cli("--project", "-", data=payload) == expected, "stdin")
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "input.json"
        path.write_bytes(payload)
        expect(cli("--project", str(path)) == expected, "path")
    for bad in (b'{"schema":1,"schema":2}', b"NaN", b"1.0", b"\xff", b" " * (b.LIMIT + 1)):
        cli("--project", "-", data=bad, code=2)

    stages = fixtures["cases"][0]["stages"]
    events = [e for i in (0, 1, 2, 4) for e in stages[i]["processor_events"]]
    expect(len(events) == 5, "fixture event count")
    counts = []
    for size, now, claims, amount in ((5, 160, [None], 8000), (4, 140, ["OPEN", "CLOSED"], 5000)):
        count = 0
        for perm in itertools.permutations(events[:size]):
            for claim in claims:
                doc = b.feed()
                s = first(doc)
                s.update(as_of=now, processor_events=list(perm),
                         snapshot=dict(complete=True, observed_at=now),
                         agent_claims=[] if claim is None else
                         [dict(id="agent", claim=claim, observed_at=now)])
                compare(doc)
                r = first(b.project(doc))
                expect((r["confirmed_cents"], r["known_outstanding_cents"], r["eligible"])
                       == (amount, 8000 - amount, size == 5), ("permutation", perm, claim))
                count += 1
        counts.append(count)
    expect(counts == [120, 48], counts)

    for reverse, amount in ((False, 8000), (True, 5000)):
        doc = b.feed(reverse)
        compare(doc)
        expect(first(b.project(doc))["confirmed_cents"] == amount, "hidden feed")
        expect(recovery.analyze(doc["cases"][0])["stages"][0]["confirmed_cents"]
               == amount, "primary hidden feed")

    for changes, key, value in [
        (dict(tenant="other"), "confirmed_cents", 5000),
        (dict(destination="wrong"), "wrong_scope", 1),
        (dict(currency="EUR"), "wrong_scope", 1),
        (dict(status="PENDING", cents=0), "pending_count", 1)]:
        doc = b.feed()
        first(doc)["processor_events"][1].update(changes)
        compare(doc)
        r = first(b.project(doc))
        expect(r[key] == value and not r["eligible"], changes)

    doc = b.feed()
    s = first(doc)
    s["processor_events"].append(dict(s["processor_events"][1], cents=4000))
    compare(doc)
    expect(first(b.project(doc))["conflicts"] == 1, "equal revision")
    doc = b.feed()
    s = first(doc)
    s["snapshot"]["observed_at"] = 115
    expect(not first(b.project(doc))["proof_ok"], "stale snapshot")
    s["processor_events"].append(dict(s["processor_events"][1], revision=1, observed_at=139))
    compare(doc)
    s["processor_events"][-1]["revision"] = 2
    reject(doc)
    s["snapshot"]["observed_at"] = 140
    compare(doc)
    expect(first(b.project(doc))["confirmed_cents"] == 8000, "replay dedup")
    s["processor_events"].append(dict(s["processor_events"][1], status="PENDING",
                                      receipt_id="zero", cents=0))
    compare(doc)
    expect(not first(b.project(doc))["eligible"], "zero pending")

    for field, value in (("revision", True), ("revision", 2**63), ("cents", -1),
                         ("cents", 10**12 + 1), ("observed_at", 141), ("currency", "Usd"),
                         ("receipt_id", " bad"), ("status", "PAID"), ("extra", 0)):
        doc = b.feed()
        first(doc)["processor_events"][0][field] = value
        reject(doc)
    for edit in (
        lambda d: d["cases"].append(copy.deepcopy(d["cases"][0])),
        lambda d: d["cases"][0]["stages"].append(dict(first(d), id="same-time")),
        lambda d: d["cases"][0]["stages"].append(dict(first(d), as_of=141)),
        lambda d: d["cases"][0]["commitment"].update(promise_cents=15001),
        lambda d: first(d).update(as_of=False),
        lambda d: first(d)["snapshot"].update(observed_at=None),
        lambda d: first(d)["snapshot"].update(complete=1),
        lambda d: first(d)["agent_claims"].append(dict(id="a", claim="OPEN", observed_at=141)),
        lambda d: first(d).update(processor_events=[{}] * 10001),
    ):
        doc = b.feed()
        edit(doc)
        reject(doc)

    demo = cli("--demo")
    for name, scenario in demo.items():
        result = scenario["result"]
        expect(result["verdict"] == ("CORROBORATED" if name == "matching" else "REVIEW"), name)
    for name in ("shared_old", "missing", "repeated"):
        expect(demo[name]["result"]["distinct_sources"] == 1, name)
    expect("CONTRADICTION" in demo["reversal"]["result"]["reason"], "reversal")
    c = b.feed()["cases"][0]["commitment"]
    a, other = demo["matching"]["observations"]
    disagreement = dict(demo["reversal"]["observations"][-1], source_id="ledger")
    for observations, reason in [
        ([a, other, disagreement], "SOURCE_DISAGREEMENT"),
        ([a, dict(other, snapshot=dict(complete=True, observed_at=110))], "STALE_OR_INCOMPLETE"),
        ([a, dict(other, scope=dict(other["scope"], destination="other"))], "SCOPE_OR_TIME_MISMATCH"),
        ([a, dict(other, as_of=139, snapshot=dict(complete=True, observed_at=139))],
         "SCOPE_OR_TIME_MISMATCH")]:
        result = b.corroborate(observations, c, 140)
        expect(result["verdict"] == "REVIEW" and reason in result["reason"], reason)
    return dict(ok=True, fixture_stages=matched, full_permutations=counts[0],
                missing_correction_permutations=24, missing_claim_runs=counts[1],
                hidden_feed_confirmed=[8000, 5000], cli=True,
                provenance={k: v["result"] for k, v in demo.items()})


if __name__ == "__main__":
    try:
        print(json.dumps(run(), sort_keys=True))
    except Exception as exc:
        print(json.dumps(dict(ok=False, error=str(exc), traceback=traceback.format_exc())))
        sys.exit(1)
