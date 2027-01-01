import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).with_name("recovery.py")


def cli(*args, data=b""):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args],
                          input=data, capture_output=True, timeout=20)


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        exported = cli("--export")
        demo = cli("--demo")
        assert exported.returncode == demo.returncode == 0
        cls.raw = exported.stdout
        cls.report = json.loads(demo.stdout)
        cls.cases = {x["id"]: x["stages"] for x in cls.report["cases"]}

    def run_doc(self, doc):
        proc = cli("--reconcile", "-", data=json.dumps(doc).encode())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)["cases"][0]["stages"]

    def reject(self, raw):
        proc = cli("--reconcile", "-", data=raw)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")

    def test_roundtrip(self):
        self.assertEqual(self.report["schema"], "cfa.recovery.report/v1")
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "input.json"
            path.write_bytes(self.raw)
            proc = cli("--reconcile", str(path))
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout), self.report)
        self.assertEqual(json.loads(cli("--reconcile", "-", data=self.raw).stdout),
                         self.report)

    def test_main(self):
        stages = self.cases["main"]
        self.assertEqual([s["status"] for s in stages],
                         ["HOLD", "CLOSED", "REOPENED", "HOLD", "CLOSED", "CLOSED"])
        self.assertEqual([s["confirmed_cents"] for s in stages],
                         [5000, 8000, 5000, 5000, 8000, 8000])
        self.assertEqual([s["pending_cents"] for s in stages], [3000, 0, 0, 0, 0, 0])
        self.assertEqual([s["unresolved_cents"] for s in stages],
                         [3000, 0, 3000, 3000, 0, 0])
        self.assertEqual([s["false_closure"] for s in stages],
                         [True, False, True, True, False, False])
        self.assertEqual((stages[3]["stale_count"], stages[3]["duplicate_count"]), (1, 1))
        self.assertEqual(stages[4]["receipts"], stages[5]["receipts"])
        self.assertEqual(stages[5]["duplicate_count"], 1)
        self.assertTrue(all(len(s["receipts"]) == 2 for s in stages))
        for i in (0, 2, 3):
            self.assertEqual(stages[i]["reviewer"], "owner-review")
            self.assertEqual(stages[i]["deadline"], 120)
            self.assertEqual(stages[i]["overdue"], i != 0)
        for key in ("reviewer", "deadline", "overdue"):
            self.assertIsNone(stages[1][key])

    def test_scope_and_proof(self):
        for name in ("excess", "foreign", "recipient", "missing", "stale"):
            self.assertEqual(self.cases[name][0]["status"], "HOLD")
        for name in ("control", "isolation"):
            self.assertEqual(self.cases[name][0]["status"], "CLOSED")
        self.assertEqual(self.cases["excess"][0]["excess_cents"], 3000)
        self.assertEqual(self.cases["isolation"][0]["foreign_count"], 1)
        self.assertEqual(self.cases["foreign"][0]["confirmed_cents"], 0)
        self.assertEqual(self.cases["foreign"][0]["receipts"], [])
        self.assertEqual(self.cases["recipient"][0]["wrong_scope"], ["r1"])
        for name in ("missing", "stale"):
            s = self.cases[name][0]
            self.assertFalse(s["proof_ok"])
            self.assertTrue(s["false_closure"])
            self.assertEqual(s["known_outstanding_cents"], 0)

    def test_conflict(self):
        bad, fixed = self.cases["conflict"]
        self.assertEqual(bad["conflicts"], ["r2"])
        self.assertEqual(bad["confirmed_cents"], 5000)
        self.assertEqual(bad["status"], "HOLD")
        self.assertEqual(fixed["conflicts"], [])
        self.assertEqual(fixed["status"], "CLOSED")

    def test_observation_replay_and_wrong_currency(self):
        doc = json.loads(self.raw)
        stages = doc["cases"][0]["stages"]
        stages[3]["processor_events"][1]["observed_at"] = 140
        stages[0]["processor_events"][0]["currency"] = "EUR"
        result = self.run_doc(doc)
        self.assertEqual(result[3]["duplicate_count"], 1)
        self.assertEqual(result[1]["wrong_scope"], ["r1"])
        self.assertEqual(result[1]["confirmed_cents"], 3000)
        self.assertEqual(result[1]["status"], "HOLD")

    def test_freshness_and_deadline_boundaries(self):
        doc = json.loads(self.raw)
        case = doc["cases"][0]
        case["commitment"]["deadline"] = 100
        stages = case["stages"]
        stages[1]["as_of"] = 130
        result = self.run_doc(doc)
        self.assertFalse(result[0]["overdue"])
        self.assertEqual(result[1]["status"], "CLOSED")

    def test_invalid_json(self):
        for raw in (b"", b"{", b"[]", b"\xff", b'{"cases":[],"cases":[]}',
                    self.raw.replace(b'"cents": 5000', b'"cents": 5000, "cents": 5000', 1),
                    self.raw.replace(b"5000", b"NaN", 1),
                    self.raw.replace(b"5000", b"Infinity", 1),
                    self.raw.replace(b"5000", b"5e3", 1)):
            with self.subTest(raw=raw[:30]):
                self.reject(raw)

    def test_invalid_fields(self):
        for change in (
            lambda d, c, s, e: d.update(extra=True),
            lambda d, c, s, e: d["cases"].append(c),
            lambda d, c, s, e: c["stages"].append(s),
            lambda d, c, s, e: c["commitment"].update(promise_cents=15001),
            lambda d, c, s, e: c["commitment"].update(reviewer=""),
            lambda d, c, s, e: c["stages"][1].update(as_of=99),
            lambda d, c, s, e: s["snapshot"].update(complete=1),
            lambda d, c, s, e: s["snapshot"].update(observed_at=99),
            lambda d, c, s, e: s["snapshot"].update(observed_at=101),
            lambda d, c, s, e: s["agent_claims"][0].update(observed_at=101),
            lambda d, c, s, e: s.update(processor_events={}),
            lambda d, c, s, e: e.update(observed_at=101),
            lambda d, c, s, e: e.update(revision=True),
            lambda d, c, s, e: e.update(cents=-1),
            lambda d, c, s, e: e.update(cents="5000"),
            lambda d, c, s, e: e.update(status="PAID"),
            lambda d, c, s, e: e.pop("destination"),
        ):
            doc = json.loads(self.raw)
            case = doc["cases"][0]
            stage = case["stages"][0]
            change(doc, case, stage, stage["processor_events"][0])
            with self.subTest(line=change.__code__.co_firstlineno):
                self.reject(json.dumps(doc).encode())


if __name__ == "__main__":
    unittest.main()
