import copy
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import impact

SCRIPT = Path(__file__).with_name("impact.py")


def cli(*args, raw=b""):
    return subprocess.run([sys.executable, str(SCRIPT), *args], input=raw,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def rows(data):
    return {(r["tenant"], r["id"]): r
            for r in impact.analyze(data)["decisions"]}


def proof(name="report", version=1):
    return {"kind": "proof", "id": name, "version": version}


def decision(name):
    return {"kind": "decision", "id": name}


def slow_supported(groups, fresh):
    known = set(fresh)
    while True:
        added = {key for key, alternatives in groups.items()
                 if key not in known and any(
                     all(ref in known for ref in group)
                     for group in alternatives)}
        if not added:
            return known
        known.update(added)


def support_graph(shape, size):
    anchor = ('T1', 'anchor', 1)
    groups = {}
    previous = anchor
    for i in range(size):
        key = ('T1', 'D' + str(i))
        groups[key] = [[previous if shape == 'chain' else anchor]]
        previous = key
    return groups, {anchor}


def benchmark_supported():
    from time import perf_counter

    for shape in ('chain', 'fanout'):
        for size in (600, 10000):
            groups, fresh = support_graph(shape, size)
            algorithms = (slow_supported, impact.supported) if size == 600 else (impact.supported,)
            for algorithm in algorithms:
                start = perf_counter()
                before = algorithm(groups, fresh)
                after = algorithm(groups, set())
                elapsed = perf_counter() - start
                if before != set(groups) | fresh or after:
                    raise AssertionError('unexpected support result')
                print(f'{shape} {size} {algorithm.__name__}: {elapsed:.6f}s')


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.data = impact.demo()

    def test_supported_matches_slow_reference(self):
        rng = random.Random(20270101)
        proofs = [('T1', 'P' + str(i), 1) for i in range(5)]
        missing = [('T1', 'absent'), ('T1', 'missing', 1)]
        for case in range(500):
            keys = [('T1', 'D' + str(i)) for i in range(rng.randint(2, 12))]
            pool = proofs + keys + missing
            groups = {}
            for key in keys:
                alternatives = []
                for _ in range(rng.randint(1, 4)):
                    group = [rng.choice(pool) for _ in range(rng.randint(1, 4))]
                    if rng.randrange(3) == 0:
                        group.append(rng.choice(group))
                    alternatives.append(group)
                groups[key] = alternatives
            # Include a cycle with an independent, removable anchor.
            groups[keys[0]].extend([[keys[1]], [proofs[0], proofs[0]]])
            groups[keys[1]].append([keys[0]])
            fresh = {p for p in proofs if rng.randrange(2)} | {proofs[0]}
            invalid = {p for p in proofs if rng.randrange(2)} | {proofs[0]}
            for stage, available in (('before', fresh), ('after', fresh - invalid)):
                with self.subTest(case=case, stage=stage):
                    expected = slow_supported(groups, available)
                    self.assertEqual(impact.supported(groups, available), expected)

    def test_supported_duplicate_refs_cycles_and_empty_groups(self):
        anchor = ('T1', 'anchor', 1)
        missing = ('T1', 'missing', 1)
        a, b, c, d, e, f, g, h = [('T1', name) for name in 'ABCDEFGH']
        groups = {
            a: [[b], [anchor, anchor]],
            b: [[a, a]],
            c: [[a, b, b], [anchor]],
            d: [[c, missing]],
            e: [[e]],
            f: [[]],
            g: [[f, f]],
            h: [],
        }
        for fresh, expected in (({anchor}, {anchor, a, b, c, f, g}),
                                (set(), {f, g})):
            with self.subTest(fresh=fresh):
                self.assertEqual(slow_supported(groups, fresh), expected)
                self.assertEqual(impact.supported(groups, fresh), expected)

    def test_supported_large_chain_and_fanout(self):
        for shape in ('chain', 'fanout'):
            with self.subTest(shape=shape):
                groups, fresh = support_graph(shape, 10000)
                before = impact.supported(groups, fresh)
                self.assertEqual(before, set(groups) | fresh)
                self.assertEqual(len(before), 10001)
                after = impact.supported(groups, set())
                self.assertEqual(after, set())

    def test_expected_statuses_and_scope(self):
        original = copy.deepcopy(self.data)
        result = rows(self.data)
        expected = {
            "T1": ["REOPEN", "KEEP", "REOPEN", "KEEP", "REVIEW",
                   "REVIEW", "REVIEW", "REVIEW", "OPEN"],
            "T2": ["KEEP", "KEEP", "KEEP", "KEEP", "REVIEW",
                   "REVIEW", "REVIEW", "REVIEW", "OPEN"],
        }
        self.assertEqual(len(result), 18)
        for tenant, statuses in expected.items():
            for i, status in enumerate(statuses, 1):
                row = result[tenant, "D" + str(i)]
                self.assertEqual(row["status"], status)
                self.assertEqual(row["candidate"],
                                 tenant == "T1" and i in (1, 2, 3, 4, 9))
        self.assertEqual(result["T1", "D1"]["broken"], [proof()])
        self.assertEqual(result["T1", "D2"]["broken"], [proof()])
        self.assertEqual(result["T1", "D3"]["broken"], [decision("D1")])
        self.assertEqual(result["T1", "D4"]["broken"], [])
        self.assertEqual(result["T1", "D5"]["unavailable_before"],
                         [proof("missing")])
        self.assertEqual(self.data, original)

    def test_and_or_and_transitive_alternate(self):
        ds = self.data["decisions"]
        ds[0]["alternatives"] = [[proof(), proof("independent")]]
        ds[2]["alternatives"] = [[decision("D1")], [decision("D2")]]
        ds[3]["alternatives"] = [[decision("D3"), proof("missing")]]
        result = rows(self.data)
        self.assertEqual(result["T1", "D1"]["status"], "REOPEN")
        self.assertEqual(result["T1", "D3"]["status"], "KEEP")
        self.assertEqual(result["T1", "D4"]["status"], "REVIEW")
        self.data["invalidate"].append(
            {"tenant": "T1", "id": "independent", "version": 1})
        result = rows(self.data)
        self.assertEqual(result["T1", "D2"]["status"], "REOPEN")
        self.assertEqual(result["T1", "D3"]["status"], "REOPEN")

    def test_cycles_anchor_and_missing_decision(self):
        ds = self.data["decisions"]
        ds[5]["alternatives"].append([proof()])
        ds[4]["alternatives"] = [[decision("absent")]]
        result = rows(self.data)
        for name in ("D6", "D7"):
            self.assertEqual(result["T1", name]["status"], "REOPEN")
            self.assertTrue(result["T1", name]["candidate"])
        self.assertEqual(result["T1", "D5"]["status"], "REVIEW")
        ds[6]["alternatives"].append([proof("independent")])
        result = rows(self.data)
        for name in ("D6", "D7"):
            self.assertEqual(result["T1", name]["status"], "KEEP")

    def test_exact_version_and_no_invalidation(self):
        other = dict(self.data["proofs"][0], version=2)
        self.data["proofs"].append(other)
        self.data["decisions"][0]["alternatives"] = [[proof(version=2)]]
        result = rows(self.data)
        self.assertEqual(result["T1", "D1"]["status"], "KEEP")
        self.assertFalse(result["T1", "D1"]["candidate"])
        self.data["invalidate"] = []
        self.assertFalse(any(r["candidate"] for r in rows(self.data).values()))

    def test_stale_invalid_and_boundary(self):
        for changes in ({"observed_at": 89}, {"valid": False}):
            data = copy.deepcopy(self.data)
            data["proofs"][0].update(changes)
            result = rows(data)
            self.assertEqual(result["T1", "D1"]["status"], "REVIEW")
            self.assertEqual(result["T1", "D3"]["status"], "REVIEW")
            self.assertEqual(result["T1", "D2"]["status"], "KEEP")
            self.assertEqual(result["T1", "D1"]["broken"], [])
        self.assertEqual(rows(self.data)["T1", "D1"]["status"], "REOPEN")

    def test_strict_validation(self):
        cases = [
            lambda x: x.update(as_of=True),
            lambda x: x.update(extra=1),
            lambda x: x.update(schema="wrong"),
            lambda x: x["proofs"].append(x["proofs"][0]),
            lambda x: x["decisions"].append(x["decisions"][0]),
            lambda x: x["proofs"][0].update(observed_at=101),
            lambda x: x["proofs"][0].update(observed_at=False),
            lambda x: x["proofs"][0].update(version=True),
            lambda x: x["proofs"][0].update(max_age=-1),
            lambda x: x["proofs"][0].update(valid=1),
            lambda x: x["decisions"][0].update(closed=1),
            lambda x: x["decisions"][0].update(owner=""),
            lambda x: x["decisions"][0].update(id=" "),
            lambda x: x["decisions"][0].update(alternatives=[]),
            lambda x: x["decisions"][0].update(alternatives=[[]]),
            lambda x: x["decisions"][0].update(alternatives=[[{}]]),
            lambda x: x["decisions"][0].update(
                alternatives=[[dict(proof(), tenant="T2")]]),
            lambda x: x["decisions"][0].update(
                alternatives=[[dict(decision("D2"), version=1)]]),
            lambda x: x["decisions"][0].update(
                alternatives=[[{"kind": "proof", "id": "report"}]]),
            lambda x: x["invalidate"][0].update(tenant="T3"),
            lambda x: x["invalidate"][0].update(version=2),
            lambda x: x["invalidate"][0].update(version=True),
        ]
        for i, change in enumerate(cases):
            with self.subTest(case=i):
                data = copy.deepcopy(self.data)
                change(data)
                with self.assertRaises(ValueError):
                    impact.analyze(data)

    def test_cli_roundtrip_deterministic_and_minimal(self):
        exported = cli("--export")
        self.assertEqual(exported.returncode, 0)
        self.assertEqual(json.loads(exported.stdout), self.data)
        demo = cli("--demo")
        stdin = cli("--analyze", "-", raw=exported.stdout)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_bytes(exported.stdout)
            file_result = cli("--analyze", str(path))
        for result in (demo, stdin, file_result):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, demo.stdout)
            self.assertEqual(result.stderr, b"")
        report = json.loads(demo.stdout)
        self.assertEqual(report["decisions"][0]["status"], "REOPEN")
        for key in ("proofs", "observed_at", "max_age", "valid",
                    "alternatives", "invalidate", "closed"):
            self.assertNotIn(('"' + key + '"').encode(), demo.stdout)

    def test_cli_fails_closed(self):
        raw = json.dumps(self.data).encode()
        bad = [
            b"{", b"\xff", b"null", b'{"x":NaN}',
            raw.replace(b'"as_of": 100', b'"as_of": 100, "as_of": 100', 1),
            raw.replace(b'"version": 1', b'"version": 1, "version": 1', 1),
            raw.replace(b'"observed_at": 90', b'"observed_at": 101', 1),
            raw.replace(b'"version": 1', b'"version": true', 1),
            raw.replace(b'"tenant": "T1"', b'"tenant": "T3"', 1),
        ]
        for payload in bad:
            with self.subTest(payload=payload[:30]):
                result = cli("--analyze", "-", raw=payload)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")
                self.assertTrue(result.stderr)


if __name__ == "__main__":
    unittest.main()
