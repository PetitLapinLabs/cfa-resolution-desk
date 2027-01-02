# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cfa_resume import Agent, initialize, publish
from cfa_review import review


class ReviewConsistencyTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.serial = 0

    def fixture(self, name):
        self.serial += 1
        path = self.root / f"incident-{self.serial}.db"
        initialize(path, "incident", name)
        return path

    def assertHold(self, answer):
        self.assertEqual(answer["status"], "hold")
        self.assertEqual(answer["reason"], "invalid_or_unavailable")
        self.assertIs(answer["action_allowed"], False)
        self.assertEqual(set(answer), {
            "status", "reason", "action_allowed", "turns",
            "fresh_turns", "replay_turns", "total_charged",
        })

    def test_malformed_public_replies(self):
        for fixture, intent, field, value in (
            ("verified", "CHECK", "request_id", None),
            ("verified", "CHALLENGE", "request_id", None),
            ("silent", "ASK", "request_id", None),
            ("verified", "CHECK", "status", "invented"),
            ("verified", "CHALLENGE", "status", "invented"),
            ("verified", "CHECK", "result", "access_observed"),
            ("verified", "CHALLENGE", "result", "condition_active"),
            ("silent", "ASK", "investigation_result", "condition_resolved"),
        ):
            with self.subTest(intent=intent, field=field, value=value):
                real = Agent(self.fixture(fixture)).turn
                changes = []

                def corrupt(obj):
                    reply = real(obj)
                    if obj["intent"] == intent:
                        original = reply.pop(field)
                        if value is not None:
                            reply[field] = value
                        changes.append(original)
                    return reply

                answer = review(corrupt, "incident")
                self.assertEqual(len(changes), 1)
                self.assertNotEqual(changes[0], value)
                self.assertHold(answer)

    def test_contradictory_same_revision_hosts(self):
        for first, second, target in (
            ("verified", "breach", "CHALLENGE"),
            ("silent", "verified", "ASK"),
        ):
            with self.subTest(first=first, second=second, target=target):
                original = Agent(self.fixture(first)).turn
                replacement = Agent(self.fixture(second)).turn
                pairs = []

                def switch(obj):
                    left, right = original(obj), replacement(obj)
                    pairs.append((left, right))
                    return right if obj["intent"] == target else left

                answer = review(switch, "incident")
                self.assertEqual(pairs[-1][0]["intent"], target)
                for left, right in pairs:
                    for field in ("case_id", "revision", "request_id", "intent"):
                        self.assertEqual(left[field], right[field])
                left, right = pairs[-1]
                self.assertNotEqual(left["findings"], right["findings"])
                self.assertHold(answer)

    def test_revision_jump_restarts_review_without_issuing_question(self):
        path = self.fixture("verified")
        real = Agent(path).turn
        calls = []

        def advance(obj):
            if len(calls) == 1:
                publish(path, "silent", 5)
            reply = real(obj)
            calls.append((reply["intent"], reply["revision"]))
            return reply

        answer = review(advance, "incident")
        self.assertEqual(calls, [
            ("CHECK", 1), ("CHALLENGE", 5), ("CHECK", 5),
            ("CHALLENGE", 5), ("ASK", 5),
        ])
        self.assertEqual(answer["status"], "reviewed")
        self.assertEqual(answer["revision"], 5)
        self.assertEqual(answer["review_state"], "WAIT_FOR_HOST_EVIDENCE")
        self.assertEqual([step["intent"] for step in answer["trace"]],
                         ["CHECK", "CHALLENGE", "ASK"])
        self.assertIs(answer["action_allowed"], False)
        self.assertIsNone(answer["next_intent"])
        self.assertEqual(answer["question_packet"]["revision"], 5)
        self.assertIs(answer["question_packet"]["issued"], False)


if __name__ == "__main__":
    unittest.main()
