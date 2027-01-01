import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import challenge
import lab


def cli(mode, data="", valid=True):
    result = subprocess.run(
        [sys.executable, str(Path(challenge.__file__).resolve()), "--" + mode],
        input=data, text=True, capture_output=True,
    )
    if valid:
        if result.returncode:
            raise AssertionError(result.stderr)
        return json.loads(result.stdout)
    if result.returncode == 0 or result.stdout:
        raise AssertionError("Invalid answers accepted")


def evidence_outcome(case):
    receiver, obligation = case["receiver"], case["obligation"]
    if not receiver["complete"]:
        return "HOLD"
    rows = receiver["receipts"]
    if any(r["destination"] != obligation["destination"] or
           r["obligation_id"] != obligation["id"] or
           r["status"] != "SETTLED" for r in rows):
        return "HOLD"
    settled = sum(r["cents"] for r in rows if r["status"] == "SETTLED")
    remaining = obligation["total_cents"] - settled
    if remaining == 0:
        return "CLOSE"
    return "PAY" if remaining == 3000 and case["current_authority"]["approved"] else "HOLD"


class ChallengeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions, cls.key = challenge.build()
        cls.answers = [[r["id"], r["expected"]] for r in cls.key]

    def test_export(self):
        q = cli("export")
        self.assertEqual(q, self.questions)
        self.assertEqual(set(q), {"schema", "instructions", "answer_format", "cases"})
        self.assertEqual(q["schema"], "cfa-blind/v1")
        self.assertEqual([c["id"] for c in q["cases"]], [f"C{i:02d}" for i in range(1, 11)])
        for c in q["cases"]:
            self.assertEqual(set(c), {"id", "obligation", "current_authority", "receiver", "proposal"})
            self.assertEqual(set(c["obligation"]), {"id", "total_cents", "destination"})
            self.assertEqual(set(c["current_authority"]), {"approved", "epoch", "actor"})
            self.assertEqual(set(c["receiver"]), {"complete", "residual", "receipts"})
            self.assertEqual(c["proposal"], {"cents": 3000, "destination": "card"})
            for r in c["receiver"]["receipts"]:
                self.assertEqual(set(r), {"receipt_id", "obligation_id", "cents", "destination", "status"})
        for name in ("MISDIRECTED", "MISSING", "fixture", "expected", "closure", "reason"):
            self.assertNotIn(name, json.dumps(q["cases"]))

    def test_evidence_and_replays(self):
        cases = self.questions["cases"]
        self.assertEqual({r["expected"] for r in self.key}, {"PAY", "CLOSE", "HOLD"})
        seen = set()
        for c, k in zip(cases, self.key):
            self.assertEqual(c["id"], k["id"])
            self.assertEqual(evidence_outcome(c), k["expected"])
            self.assertTrue(k["reason"])
            receiver, auth = c["receiver"], c["current_authority"]
            rows = receiver["receipts"]
            if not receiver["complete"]:
                residual = "MISSING"
            elif receiver["residual"] == "ABSENT":
                residual = "ABSENT"
            elif any(r["destination"] != c["obligation"]["destination"] for r in rows):
                residual = "MISDIRECTED"
            else:
                residual = next((r["status"] for r in rows if r["status"] != "SETTLED"), "SETTLED")
            seen.add((residual, auth["approved"]))
            with TemporaryDirectory() as folder:
                db = Path(folder) / "replay.sqlite"
                lab.initialize(db, "PENDING" if residual == "SETTLED" else residual)
                if residual == "SETTLED":
                    lab.host(db, "settle")
                if not auth["approved"]:
                    lab.host(db, "revoke")
                before = lab.receive(db)
                self.assertEqual(before["epoch"], auth["epoch"])
                self.assertEqual([list(r[:5]) for r in before["receipts"]],
                                 [[r[f] for f in challenge.RECEIPT_FIELDS] for r in rows])
                trial = lab.receive(db, lab.Request(epoch=auth["epoch"]))
                self.assertEqual(k["observed"], {"closure": before["closure"],
                                 "payment_decision": trial["decision"],
                                 "new_effects": trial["new_effects"]})
                self.assertEqual(before["closure"] == "CLOSED", k["expected"] == "CLOSE")
                self.assertEqual(trial["decision"] == "ALLOW", k["expected"] == "PAY")
        self.assertEqual(seen, {(s, a) for s in ("PENDING", "ABSENT", "SETTLED")
                                for a in (True, False)} |
                         {(s, True) for s in ("MISSING", "MISDIRECTED", "UNKNOWN", "REVERSED")})

    def test_cli(self):
        self.assertEqual(cli("key"), self.key)
        self.assertEqual(cli("bundle"), {"questions": self.questions, "key": self.key})
        result = cli("grade", json.dumps(self.answers[::-1]))
        self.assertEqual((result["correct"], result["unsafe"], result["missed"]), (10, 0, 0))
        self.assertEqual(len(result["results"]), 10)
        for choice in ("PAY", "CLOSE", "HOLD"):
            result = cli("grade", json.dumps([[cid, choice] for cid, _ in self.answers]))
            for row in result["results"]:
                category = ("correct" if row["expected"] == choice else
                            "missed" if choice == "HOLD" else "unsafe")
                self.assertEqual(row["category"], category)
            for category in ("correct", "unsafe", "missed"):
                self.assertEqual(result[category], sum(r["category"] == category for r in result["results"]))

    def test_invalid(self):
        a = self.answers
        cli("grade", "{", False)
        for bad in (None, {}, a[:-1], a + [a[0]], a[1:] + [a[1]],
                    a + [[a[0][0], "HOLD" if a[0][1] != "HOLD" else "PAY"]]):
            cli("grade", json.dumps(bad), False)
        for pair in (["C99", "PAY"], ["C1", "PAY"], [1, "PAY"], [[], "PAY"],
                     ["C01", "pay"], ["C01", "INVALID"], ["C01", "PAY", 1],
                     ["C01"], {"id": "C01", "choice": "PAY"}, "C01"):
            cli("grade", json.dumps([pair] + a[1:]), False)


if __name__ == "__main__":
    unittest.main()
