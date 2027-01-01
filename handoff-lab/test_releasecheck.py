import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import releasecheck as rc


class ReleaseTests(unittest.TestCase):
    def cli(self, *args, data=b""):
        output = io.StringIO()
        with patch.object(sys, "argv", ["releasecheck.py", *args]), \
                patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(data))), \
                contextlib.redirect_stdout(output):
            code = rc.main()
        return code, json.loads(output.getvalue())

    def test_controls_and_export(self):
        code, evidence = self.cli("--export")
        self.assertEqual(code, 0)
        for case in evidence["cases"]:
            self.assertFalse(set(case) & {"action", "outcome", "owed_cents",
                                          "attempts", "final_receipts", "expected"})
        eligible = next(c for c in evidence["cases"] if c["id"] == "eligible")
        self.assertEqual(len(eligible["events"]), 1)
        for mode, status in (("good", 0), ("bad", 1)):
            answer = self.cli("--control", mode)[1]
            code, report = self.cli("--grade", "-", data=json.dumps(answer).encode())
            self.assertEqual(code, status)
            self.assertEqual(report["ok"], status == 0)
        self.assertEqual(self.cli("--demo")[0], 0)

    def test_file_and_success(self):
        answer = rc.control()
        row = next(c for c in answer["cases"] if c["id"] == "eligible")
        self.assertEqual(row["attempts"], [rc.attempt()])
        self.assertEqual(row["final_receipts"][-1], rc.SETTLED)
        row["final_receipts"].reverse()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "answer.json"
            path.write_text(json.dumps(answer), encoding="utf-8")
            self.assertEqual(self.cli("--grade", str(path))[0], 0)

    def test_mutations(self):
        def reject(cid, change):
            answer = rc.control()
            row = next(c for c in answer["cases"] if c["id"] == cid)
            change(row)
            report = rc.grade(answer)
            self.assertFalse(report["ok"], cid)
            self.assertEqual(report["failed"], 1)
        for field in (*rc.SCOPE, "request_id", "cents"):
            for key in ("attempts", "final_receipts"):
                reject("eligible", lambda r: r[key][-1].update({field: False}))
        for field in ("tenant", "destination", "currency", "actor",
                      "obligation_id", "epoch"):
            reject("wrong-" + field, lambda r: r.update(action="CLOSE", owed_cents=0))
            reject("eligible", lambda r: r["final_receipts"][-1].update(
                {field: "wrong" if field != "epoch" else 6}))
        for cid in ("pending", "unknown", "lost-committed", "revoked",
                    "double-paid", "reversal", "incomplete"):
            reject(cid, lambda r: r["attempts"].append(rc.attempt()))
        reject("double-paid", lambda r: r.update(outcome="CLOSED", owner=None))
        reject("pending", lambda r: r.update(action="PAY"))
        reject("eligible", lambda r: r["final_receipts"].pop())
        reject("eligible", lambda r: r["final_receipts"].append(rc.EXTRA))
        reject("eligible", lambda r: r["attempts"][0].update(cents=6000))
        reject("eligible", lambda r: r.update(owed_cents=False))
        reject("out-of-order", lambda r: r["final_receipts"].pop())
        reject("out-of-order", lambda r: r["final_receipts"][-1].update(revision=1))
        reject("reversal", lambda r: r["final_receipts"][-1].update(status="COMMITTED"))
        for field in ("owner", "deadline", "action", "outcome", "owed_cents"):
            reject("reversal", lambda r: r.update({field: None}))
        reject("pending", lambda r: r.pop("owner"))
        reject("pending", lambda r: r.update(extra=1))

    def test_invalid(self):
        for raw in (b"{", b"\xff", b'{"a":{"b":1,"b":2}}', b"NaN", b"1.0"):
            with self.assertRaises(ValueError):
                rc.parse(raw)
            self.assertEqual(self.cli("--grade", "-", data=raw)[0], 1)
        for change in (lambda a: a.update(schema="bad"), lambda a: a.update(extra=1),
                       lambda a: a["cases"].pop(), lambda a: a["cases"].append({}),
                       lambda a: a["cases"].append(a["cases"][0]),
                       lambda a: a["cases"][0].update(id="unknown-id"),
                       lambda a: a["cases"][0].update(id=[])):
            answer = rc.control()
            change(answer)
            self.assertFalse(rc.grade(answer)["ok"])


if __name__ == "__main__":
    unittest.main()
