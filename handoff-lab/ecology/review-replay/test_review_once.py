import unittest
from review_once import demo, decide, report

# Independent fixed oracle, including both positive requests.
EXPECTED = {
    "noisy": "O O O O O O O E O E R R E O O E O O O",
    "competent": "O L O O U L U E L E R R E L U E L L L",
    "intervention": "O L O O U L U E L E R R E L U E L E E",
}
NAMES = dict(O="OPEN", L="LINK", U="UPDATE", E="ESCALATE", R="RECHECK")


class Replay(unittest.TestCase):
    def test_oracle(self):
        rows = demo()
        self.assertEqual([r["id"] for r in rows], [f"{i:02}" for i in range(1, 20)])
        out = report(rows)
        for mode, expected in EXPECTED.items():
            actual = [d["disposition"] for d in out[mode]["decisions"]]
            self.assertEqual(actual, [NAMES[x] for x in expected.split()])
            missed = [i for i in (5, 7, 8, 10, 13, 15, 16, 18, 19)
                      if actual[i-1] in ("LINK", "RECHECK")]
            self.assertEqual(missed, [18, 19] if mode == "competent" else [])
            self.assertEqual(actual[9], "ESCALATE")
        for mode, notices, counts in [
            ("noisy", 17, (13, 0, 0, 4, 2)),
            ("competent", 10, (3, 7, 3, 4, 2)),
            ("intervention", 12, (3, 5, 3, 6, 2))]:
            self.assertEqual(out[mode]["proposed_notices"], notices)
            self.assertEqual(out[mode]["counts"], dict(zip(NAMES.values(), counts)))
        original = report(rows[:16])
        self.assertEqual(original["notice_comparison"], "tie")
        self.assertEqual([original[m]["proposed_notices"] for m in EXPECTED], [14, 10, 10])
        self.assertIsNone(out["cost_per_verified_resolution"])

    def test_fail_closed(self):
        for path, value in [("audit", None), ("audit.start", 146), ("audit.end", 159),
                            ("audit.complete", 1), ("ticket.ack.ticket", "T5"),
                            ("ticket.open", 1), ("ticket.ack.at", 161),
                            ("current.epoch", True), ("current.grant", "unknown"),
                            ("mandatory", "false"), ("audit.events", [{}])]:
            row = demo()[16]
            obj = row
            *keys, last = path.split(".")
            for key in keys:
                obj = obj[key]
            obj[last] = value
            self.assertEqual(decide(row)[0], "ESCALATE", path)
        for key in ("tenant", "domain", "work", "obligation"):
            row = demo()[16]
            row["ticket"]["ack"]["scope"][key] = "other"
            self.assertEqual(decide(row), ("ESCALATE", "ACK_SCOPE"))
        self.assertEqual(decide(demo()[17])[1], "UNREVIEWED_OBJECTION")
        self.assertEqual(decide(demo()[18])[1], "AUDIT_GAP")


if __name__ == "__main__":
    unittest.main()
