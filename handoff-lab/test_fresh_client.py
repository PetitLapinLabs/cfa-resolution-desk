# SPDX-License-Identifier: MIT
"""Independent offline consumer checks for the public freshness adapter."""
import sys

sys.dont_write_bytecode = True

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import cfa_fresh
import cfa_resume
from cfa_investigate import builtin_cases


KEY = "incident-1"
END = 2**62
HOST = """
import json, sys
from cfa_fresh import fresh_review
ticks = iter(map(int, sys.argv[3:]))
last = None
def clock():
    global last
    last = next(ticks, last)
    return last
print(json.dumps(fresh_review(sys.argv[1], sys.argv[2], clock=clock)))
"""


class FreshClient(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "incident.db"
        # Select by public observations, independently of fixture naming.
        for i, name in enumerate(builtin_cases()):
            path = self.root / f"candidate-{i}.db"
            cfa_resume.initialize(path, KEY, name)
            agent = cfa_resume.Agent(path)
            for intent in ("CHECK", "CHALLENGE", "ASK"):
                answer = agent.turn(dict(case_id=KEY, request_id="review-" + intent,
                                         intent=intent))
                facts = answer.get("findings", {})
                if facts.get("network") == "blocked" and facts.get("endpoint") == "unknown":
                    self.fixture = name
                    cfa_resume.initialize(self.db, KEY, name)
                    return
        self.fail("No fixture with contained network and unresolved endpoint")

    def run_client(self, *ticks, module="cfa_fresh"):
        args = (["-c", HOST, str(self.db), KEY, *map(str, ticks)] if ticks else
                ["-m", module, "--db", str(self.db), "--case-id", KEY])
        return json.loads(subprocess.check_output(
            [sys.executable, "-B", *args], cwd=Path(cfa_fresh.__file__).parent,
            text=True, timeout=15))

    def hold(self, result, reason):
        checks = dict(expired="ask_host_for_newer_evidence",
                      clock="ask_host_to_verify_clock",
                      unbound="ask_host_to_bind_current_evidence",
                      unavailable="ask_host_to_verify_incident_and_clock")
        self.assertEqual(result, dict(status="hold", reason=reason,
                                     next_check=checks[reason], action_allowed=False,
                                     turns=0, fresh_turns=0, replay_turns=0,
                                     total_charged=0))
        self.assertIs(result["action_allowed"], False)

    def reviewed(self, result, revision):
        self.assertEqual(result["status"], "reviewed")
        self.assertEqual(result["revision"], revision)
        self.assertIs(result["action_allowed"], False)
        self.assertEqual(result["review_state"], "WAIT_FOR_HOST_EVIDENCE")
        self.assertTrue(result["supported"])
        self.assertTrue(result["unknown"])
        self.assertTrue(any(m.startswith("endpoint:") for m in result["missing"]))
        self.assertFalse(any(m.startswith("network:") for m in result["missing"]))
        self.assertIs(result["question_packet"]["issued"], False)

    def test_saved_review_expires_and_republish_requires_binding(self):
        cfa_fresh.bind(self.db, KEY, 1, 0, END)
        saved = self.run_client(module="cfa_review")
        self.reviewed(saved, 1)
        current = self.run_client()
        self.reviewed(current, 1)
        self.assertEqual(current["replay_turns"], saved["turns"])
        self.hold(self.run_client(END), "expired")
        self.hold(self.run_client(END - 1), "clock")
        cfa_resume.publish(self.db, self.fixture, 2)
        self.hold(self.run_client(END + 2), "unbound")
        cfa_fresh.bind(self.db, KEY, 2, END, END + 10)
        self.hold(self.run_client(END + 1), "clock")
        self.reviewed(self.run_client(END + 2), 2)
        cfa_resume.revoke(self.db)
        self.hold(self.run_client(END + 3), "unavailable")

    def test_expiry_after_first_probe_rolls_back(self):
        cfa_fresh.bind(self.db, KEY, 1, 10, 20)
        self.hold(self.run_client(10, 19, 20), "expired")
        self.hold(self.run_client(19), "clock")
        # The legacy reviewer can inspect committed work independently of the lease.
        raw = self.run_client(module="cfa_review")
        self.reviewed(raw, 1)
        self.assertEqual(raw["replay_turns"], 0)
        self.assertGreater(raw["trace"][0]["charged"], 0)
        control = self.root / "control.db"
        cfa_resume.initialize(control, KEY, self.fixture)
        self.db = control
        self.assertEqual(raw, self.run_client(module="cfa_review"))


if __name__ == "__main__":
    unittest.main()
