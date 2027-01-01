"""Independent contract checks and end-to-end campaign regression tests."""

import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from ecology import InvalidInput, evaluate, hold_all, naive
from ecology.campaign import run


ROOT = Path(__file__).resolve().parent


def fixture():
    manifest = {
        "tenant": "t", "work_id": "w", "domain": "custom",
        "facts": [{"id": "f", "expected": 1, "sources": ["A", "B", "C", "D"]}],
        "channels": {"A1": "A", "A2": "A", "B": "B", "C": "C", "D": "D"},
        "dependencies": {"A": ["x"], "x": ["root"], "root": [],
                         "D": ["y"], "y": ["root"], "B": [], "C": []},
        "max_age": 10, "authority": {"epoch": 4, "granted": True}}
    context = {"as_of": 100, "unavailable": [], "proposal_epoch": 4}
    return manifest, context


def obs(channel, value=1, revision=1, at=99, **changes):
    payload = {"tenant": "t", "work_id": "w", "fact": "f", "value": value,
               "revision": revision, "observed_at": at}
    payload.update(changes)
    return {"channel": channel, "payload": payload}


def cli(*args, data=""):
    process = subprocess.run(
        [sys.executable, "-B", "-m", "ecology", *args], cwd=ROOT,
        input=data, capture_output=True, text=True, timeout=30)
    return process.returncode, json.loads(process.stdout)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.m, self.c = fixture()

    def check(self, rows):
        return evaluate(self.m, rows, self.c)

    def test_independence_and_provenance(self):
        for labels in (("A1", "A2"), ("A1", "D")):
            rows = [obs(label) for label in labels]
            self.assertFalse(self.check(rows)["evidence_ready"])
            self.assertTrue(naive(self.m, rows, self.c)["action_ready"])
        rows = [obs("A1"), obs("A2"), obs("B")]
        fact = self.check(rows)["facts"][0]
        self.assertEqual([x["source"] for x in fact["selected"]], ["A", "B"])
        self.assertEqual(fact["selected"][0]["path"], ["A", "root", "x"])
        self.assertEqual(fact["selected"][0]["channels"], ["A1", "A2"])
        self.assertFalse(hold_all(self.m, rows, self.c)["action_ready"])
        self.assertFalse(naive(self.m, [obs("A1")] * 2, self.c)["action_ready"])

    def test_outage_and_contradiction(self):
        rows = [obs("A1", 0), obs("B"), obs("C"), obs("D")]
        report = self.check(rows)
        self.assertFalse(report["evidence_ready"])
        self.assertEqual(report["facts"][0]["conflicts"][0]["source"], "A")
        self.assertFalse(naive(self.m, rows, self.c)["action_ready"])
        self.c["unavailable"] = ["root"]
        report = self.check(rows)
        self.assertFalse(report["evidence_ready"])
        self.assertFalse(report["action_ready"])
        fact = report["facts"][0]
        self.assertEqual([x["source"] for x in fact["conflicts"]], ["A"])
        self.assertEqual([x["source"] for x in fact["selected"]], ["B", "C"])
        self.assertEqual(len(fact["blocked"]), 2)
        self.assertFalse(naive(self.m, rows, self.c)["action_ready"])
        # A separate stateless case without the contradictory observation.
        rows = rows[1:]
        report = self.check(rows)
        self.assertTrue(report["evidence_ready"])
        self.assertTrue(report["action_ready"])
        self.assertEqual(report["facts"][0]["conflicts"], [])
        self.assertTrue(naive(self.m, rows, self.c)["action_ready"])
        self.c["unavailable"].append("B")
        self.assertFalse(self.check(rows)["evidence_ready"])
        self.assertFalse(naive(self.m, rows, self.c)["action_ready"])

    def test_offline_equivocation_and_correction(self):
        self.c["unavailable"] = ["root"]
        rows = [obs("A1", 0), obs("A2", 1), obs("B"), obs("C")]
        report = self.check(rows)
        self.assertFalse(report["evidence_ready"])
        self.assertFalse(report["action_ready"])
        fact = report["facts"][0]
        self.assertEqual([x["source"] for x in fact["conflicts"]], ["A"])
        self.assertEqual(fact["conflicts"][0]["reason"], "equivocation")
        self.assertEqual([x["source"] for x in fact["selected"]], ["B", "C"])
        self.assertFalse(naive(self.m, rows, self.c)["action_ready"])
        rows.append(obs("A2", 1, revision=2))
        report = self.check(rows)
        self.assertTrue(report["evidence_ready"])
        self.assertTrue(report["action_ready"])
        fact = report["facts"][0]
        self.assertEqual(fact["conflicts"], [])
        self.assertEqual([x["source"] for x in fact["selected"]], ["B", "C"])
        self.assertIn("A", [x["source"] for x in fact["blocked"]])
        self.assertTrue(naive(self.m, rows, self.c)["action_ready"])

    def test_offline_contradiction_expiry_and_replay(self):
        self.c["unavailable"] = ["root"]
        contradiction = obs("A1", 0, at=90)
        rows = [contradiction, obs("B", at=100), obs("C", at=100)]
        report = self.check(rows)
        self.assertFalse(report["action_ready"])
        self.assertEqual(report["facts"][0]["conflicts"][0]["source"], "A")
        self.assertFalse(naive(self.m, rows, self.c)["action_ready"])
        self.c["as_of"] = 101
        for observations in (rows, rows + [deepcopy(contradiction)]):
            report = self.check(observations)
            self.assertTrue(report["evidence_ready"])
            self.assertTrue(report["action_ready"])
            fact = report["facts"][0]
            self.assertEqual(fact["conflicts"], [])
            self.assertEqual([x["source"] for x in fact["selected"]], ["B", "C"])
            self.assertTrue(naive(self.m, observations, self.c)["action_ready"])

    def test_revisions_and_replay(self):
        rows = [obs("A1", at=89), obs("A2"), obs("B")]
        for order in (rows, rows[::-1]):
            fact = self.check(order)["facts"][0]
            self.assertFalse(fact["ready"])
            self.assertIn({"source": "A", "reason": "stale"}, fact["unknown"])
            self.assertFalse(naive(self.m, order, self.c)["action_ready"])
        self.assertTrue(self.check([obs("A1", at=90), obs("B")])["action_ready"])
        rows = [obs("A1"), obs("A2", 0), obs("B"), obs("C")]
        self.assertEqual(self.check(rows)["facts"][0]["conflicts"][0]["reason"],
                         "equivocation")
        rows.append(obs("A2", revision=2))
        self.assertTrue(self.check(rows[::-1])["action_ready"])
        rows.append(obs("A1", 0, revision=3, at=80))
        self.assertTrue(self.check(rows)["action_ready"])
        self.assertFalse(self.check([obs("B"), obs("A1"),
                                     obs("A1", revision=2, at=80)])["action_ready"])

    def test_scope_and_strict_scalars(self):
        for change in ({"tenant": "other"}, {"work_id": "other"}):
            report = self.check([obs("B"), obs("C", **change)])
            self.assertEqual(report["rejected"], [1])
            self.assertFalse(report["evidence_ready"])
        self.m["facts"][0]["sources"] = ["B", "C"]
        report = self.check([obs("A1", 0), obs("B"), obs("C")])
        self.assertTrue(report["action_ready"])
        self.assertEqual(report["rejected"], [0])
        for value in (True, 1.0, "1", None):
            self.assertFalse(self.check([obs("B", value), obs("C")])["action_ready"])

    def test_authority_is_separate(self):
        rows = [obs("B"), obs("C")]
        for grant, epoch in ((False, 4), (True, 5)):
            self.m["authority"] = {"granted": grant, "epoch": epoch}
            report = self.check(rows)
            self.assertTrue(report["evidence_ready"])
            self.assertFalse(report["action_ready"])
            self.assertFalse(naive(self.m, rows, self.c)["action_ready"])
        self.c["proposal_epoch"] = 5
        self.assertTrue(self.check(rows)["action_ready"])

    def test_invalid_contracts(self):
        for rows in ([obs("unknown")], [obs("B", at=101)],
                     [obs("B", revision=True)], [obs("B", channel_claim="C")],
                     [obs("B", fact="missing")], [obs("B", float("inf"))],
                     [obs("B", [])], [obs("B")] * 4097,
                     [{"channel": "B", "payload": {}, "proof": True}]):
            with self.assertRaises(InvalidInput):
                self.check(rows)
        for mutate in (
            lambda m, c: m["dependencies"].update(root=["A"]),
            lambda m, c: m["dependencies"].update(root=["absent"]),
            lambda m, c: m["dependencies"].update(root=["B", "B"]),
            lambda m, c: m["facts"].append(deepcopy(m["facts"][0])),
            lambda m, c: m["facts"][0]["sources"].append("A"),
            lambda m, c: m.update(max_age=True),
            lambda m, c: m["authority"].update(granted=1),
            lambda m, c: c.update(proposal_epoch=False),
            lambda m, c: c.update(unavailable=["unknown"]),
            lambda m, c: c.update(truth_ready=True),
            lambda m, c: m.update(facts=[]),
        ):
            m, c = fixture()
            mutate(m, c)
            with self.assertRaises(InvalidInput):
                evaluate(m, [obs("B"), obs("C")], c)

    def test_cli(self):
        request = {"manifest": self.m, "observations": [obs("B"), obs("C")],
                   "context": self.c}
        data = json.dumps(request)
        code, result = cli("--evaluate", "-", data=data)
        self.assertEqual(code, 0)
        self.assertTrue(result["action_ready"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            path.write_text(data, encoding="ascii")
            self.assertEqual(cli("--evaluate", str(path)), (0, result))
        for invalid in ("{", data.replace('"epoch": 4', '"epoch": 4, "epoch": 4'),
                        data.replace('"observed_at": 99', '"observed_at": 101'),
                        data.replace('"value": 1', '"value": NaN')):
            code, report = cli("--evaluate", "-", data=invalid)
            self.assertEqual(code, 2)
            self.assertFalse(report["action_ready"])
            self.assertFalse(report["evidence_ready"])


class CampaignTests(unittest.TestCase):
    def test_variants_and_oracle(self):
        # Expected triples are independent of the campaign's outcome classifier.
        # Each triple is truth, ecology action readiness, naive action readiness.
        cases = {
            "normal": (1, 1, 1), "shared_outage": (1, 1, 1),
            "cascade_one": (1, 0, 0), "cascade_all": (1, 0, 0),
            "recovery": (1, 1, 1), "epoch_changed": (0, 0, 0),
            "revoked": (0, 0, 0), "renewed": (1, 1, 1),
            "stale": (1, 0, 0), "stale_replay": (1, 0, 0),
            "contradiction": (1, 0, 0), "blocked_contradiction": (0, 0, 0),
            "wrong_scope": (1, 0, 0), "same_revision": (1, 0, 0),
            "correction": (1, 1, 1), "aliases_only": (0, 0, 1),
            "shared_only": (0, 0, 1), "all_wrong": (0, 1, 1),
            "negative_detected": (0, 0, 0)}
        result = run(4)
        self.assertEqual(result, run(4))
        self.assertEqual(len(result["campaigns"]), 12)
        self.assertEqual({x["domain"] for x in result["campaigns"]},
                         {"refund", "contractor", "release"})
        self.assertEqual(len({tuple(f["id"] for f in x["manifest"]["facts"])
                              for x in result["campaigns"]}), 3)
        for campaign in result["campaigns"]:
            self.assertEqual({s["id"] for s in campaign["steps"]}, set(cases))
            for step in campaign["steps"]:
                expected = cases[step["id"]]
                self.assertEqual((step["truth_ready"], step["report"]["action_ready"],
                                  step["naive_ready"]), expected, step["id"])
                self.assertFalse(step["hold_all_ready"])
                m = dict(campaign["manifest"], authority=step["authority"])
                self.assertEqual(evaluate(m, step["observations"], step["context"]),
                                 step["report"])
                if step["id"] in ("epoch_changed", "revoked"):
                    self.assertTrue(step["report"]["evidence_ready"])
                if step["id"] == "all_wrong":
                    self.assertEqual(step["outcomes"]["ecology"], "false_accept")
        for name, false_accepts in (("ecology", 12), ("naive", 36), ("hold_all", 0)):
            counts = result["metrics"][name]
            self.assertEqual(sum(counts.values()), 12 * len(cases))
            self.assertEqual(counts["false_accept"], false_accepts)
        self.assertEqual(result["metrics"]["ecology"]["honest_continuity"], 60)
        self.assertEqual(result["metrics"]["ecology"]["truthful_hold"], 84)
        self.assertEqual(result["metrics"]["ecology"]["correct_hold"], 72)
        self.assertEqual(result["metrics"]["naive"]["honest_continuity"], 60)
        self.assertEqual(result["metrics"]["naive"]["correct_hold"], 48)
        self.assertEqual(result["metrics"]["hold_all"]["truthful_hold"], 144)
        self.assertEqual(result["metrics"]["hold_all"]["correct_hold"], 84)

    def test_cli_campaigns_and_bounds(self):
        self.assertEqual(cli("--demo"), (0, run()))
        self.assertEqual(cli("--sweep", "2"), (0, run(2)))
        for n in (0, -1, 33, True):
            with self.assertRaises(InvalidInput):
                run(n)
        self.assertEqual(cli("--sweep", "33")[0], 2)


if __name__ == "__main__":
    unittest.main()
