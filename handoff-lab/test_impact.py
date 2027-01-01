import copy
import json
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


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.data = impact.demo()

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
