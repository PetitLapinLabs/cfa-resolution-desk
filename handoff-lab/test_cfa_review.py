# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import cfa_dialogue
import cfa_resume as host
import cfa_review as client
from cfa_investigate import builtin_cases


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def start(self, fixture="verified", revision=1, capacity=1024):
        self.path = self.root / f"case {len(list(self.root.iterdir()))} é.db"
        host.initialize(self.path, "incident", fixture, revision, capacity)
        self.turn = host.Agent(self.path).turn

    def cli(self, key="incident"):
        run = subprocess.run(
            [sys.executable, "-B", "-S", str(Path(client.__file__).resolve()),
             "--db", str(self.path), "--case-id", key],
            capture_output=True, timeout=20, check=True,
        )
        self.assertEqual(run.stderr, b"")
        self.assertEqual(len(run.stdout.splitlines()), 1)
        answer = json.loads(run.stdout)
        self.assertIs(answer["action_allowed"], False)
        return answer

    def hold(self, answer):
        self.assertEqual(answer["status"], "hold")
        self.assertIs(answer["action_allowed"], False)
        self.assertEqual(set(answer), {
            "status", "reason", "action_allowed", "turns", "fresh_turns",
            "replay_turns", "total_charged",
        })

    def test_cli_complete_still_needs_evidence(self):
        self.start("silent")
        a = self.cli()
        self.assertEqual(a["trace"][0]["status"], "complete")
        self.assertEqual([s["intent"] for s in a["trace"]],
                         ["CHECK", "CHALLENGE", "ASK"])
        self.assertEqual(a["review_state"], "WAIT_FOR_HOST_EVIDENCE")
        self.assertIs(a["question_packet"]["issued"], False)
        self.assertEqual(a["question_packet"]["scope"], "endpoint")
        self.assertTrue(a["supported"])
        self.assertTrue(a["unknown"])
        self.assertTrue(a["does_not_imply"])
        self.assertTrue(a["refs"])
        again = self.cli()
        self.assertEqual(again["replay_turns"], 3)
        self.assertEqual(again["total_charged"], 0)
        self.assertEqual(again["question_packet"], a["question_packet"])

    def test_fixtures_against_local_baseline(self):
        for fixture in builtin_cases():
            with self.subTest(fixture=fixture):
                self.start(fixture)
                a = self.cli()
                expected = cfa_dialogue.review(fixture)
                for key in ("review_state", "next_intent", "supported", "unknown",
                            "missing", "does_not_imply", "total_charged"):
                    self.assertEqual(a[key], expected[key])
                self.assertEqual(a["refs"], expected["trace"][-1]["refs"])
                self.assertEqual(a["fresh_turns"], len(expected["trace"]))

    def test_lost_committed_turn_then_fresh_process(self):
        for lost in (1, 2, 3):
            with self.subTest(lost=lost):
                self.start("silent")
                replies = []

                def lose(obj):
                    a = self.turn(obj)
                    replies.append(a)
                    if len(replies) == lost:
                        raise OSError("response lost")
                    return a

                failed = client.review(lose, "incident")
                self.hold(failed)
                self.assertEqual(len(replies), lost)
                self.assertEqual(failed["total_charged"],
                                 sum(a["charged"] for a in replies[:-1]))
                retry = self.cli()
                self.assertEqual(retry["replay_turns"], lost)
                self.assertEqual(retry["fresh_turns"], 3 - lost)
                self.assertEqual(retry["total_charged"],
                                 sum(s["charged"] for s in retry["trace"][lost:]))
                self.assertEqual(self.cli()["total_charged"], 0)

    def test_publish_before_followup(self):
        for interrupt, old, new in (
            ("CHALLENGE", "verified", "silent"),
            ("ASK", "silent", "verified"),
        ):
            with self.subTest(interrupt=interrupt):
                self.start(old)
                calls = []

                def change(obj):
                    if obj["intent"] == interrupt and not any(
                            a["revision"] == 2 for a in calls):
                        host.publish(self.path, new, 2)
                    a = self.turn(obj)
                    calls.append(a)
                    return a

                a = client.review(change, "incident")
                self.assertEqual(a["revision"], 2)
                index = next(i for i, r in enumerate(calls) if r["revision"] == 2)
                self.assertEqual(calls[index + 1]["intent"], "CHECK")
                self.assertEqual(a["turns"], len(calls))
                self.assertEqual(a["total_charged"], sum(r["charged"] for r in calls))
                self.assertGreater(a["total_charged"],
                                   sum(s["charged"] for s in a["trace"]))
                self.assertEqual(len(a["trace"]), len(calls) - index - 1)
                stable = self.cli()
                for key in ("supported", "unknown", "does_not_imply", "refs",
                            "review_state", "missing", "question_packet"):
                    self.assertEqual(a.get(key), stable.get(key))
                self.assertEqual(stable["total_charged"], 0)

    def test_revoke_and_rejection(self):
        self.start()

        def revoke(obj):
            if obj["intent"] == "CHALLENGE":
                host.revoke(self.path)
            return self.turn(obj)

        self.hold(client.review(revoke, "incident"))
        self.hold(self.cli())
        self.start(capacity=1)
        self.hold(self.cli())
        self.hold(self.cli("other"))

    def test_regression_after_discard(self):
        self.start()
        old = self.turn(dict(case_id="incident", request_id="review-CHECK",
                             intent="CHECK"))
        calls = []

        def stale(obj):
            calls.append(obj["intent"])
            if len(calls) == 2:
                host.publish(self.path, "silent", 2)
            if len(calls) == 3:
                return old
            return self.turn(obj)

        self.hold(client.review(stale, "incident"))
        self.assertEqual(calls, ["CHECK", "CHALLENGE", "CHECK"])

    def test_churn_bound(self):
        self.start()
        calls = []

        def churn(obj):
            calls.append(obj["intent"])
            if obj["intent"] != "CHECK":
                host.publish(self.path, "verified", len(calls))
            return self.turn(obj)

        a = client.review(churn, "incident")
        self.hold(a)
        self.assertEqual(a["reason"], "turn_limit")
        self.assertEqual(calls, ["CHECK", "CHALLENGE"] * 3)

    def test_invalid_responses(self):
        self.start("silent")
        for changes in (
            dict(next_intent=None, review_state="RESOLVED_IN_SCOPE"),
            dict(next_intent="CHECK"), dict(review_state="QUESTION_NEEDED"),
            dict(action_allowed=True), dict(action_allowed=0),
            dict(case_id="other"), dict(request_id="other"), dict(intent="ASK"),
            dict(charged=True), dict(charged=-1), dict(charged=999),
            dict(spent=False), dict(replay=1), dict(revision=True),
            dict(status="rejected"), dict(result="investigation_error"),
            dict(refs=["invented"]), dict(supported=["invented"]),
        ):
            with self.subTest(changes=changes):
                def corrupt(obj):
                    return dict(self.turn(obj), **changes)

                self.hold(client.review(corrupt, "incident"))

        def issued(obj):
            a = self.turn(obj)
            if obj["intent"] == "ASK":
                a["question_packet"]["issued"] = True
            return a

        self.hold(client.review(issued, "incident"))


if __name__ == "__main__":
    unittest.main()
