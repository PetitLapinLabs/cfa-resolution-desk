# SPDX-License-Identifier: MIT
import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import cfa_fresh as fresh
import cfa_resume as resume
import cfa_review as consumer


class FreshTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "synthetic evidence.db"
        resume.initialize(self.path, "incident", "verified")

    def bind(self, rev=1, start=10, end=20):
        fresh.bind(self.path, "incident", rev, start, end)

    def at(self, now, key="incident"):
        result = fresh.fresh_review(self.path, key, clock=lambda: now)
        self.assertIs(result["action_allowed"], False)
        return result

    def hold(self, result):
        self.assertEqual(result["status"], "hold")
        self.assertIs(result["action_allowed"], False)
        self.assertEqual(result["total_charged"], 0)
        self.assertTrue(result["next_check"])
        self.assertEqual(set(result), {"status", "reason", "next_check",
                         "action_allowed", "turns", "fresh_turns",
                         "replay_turns", "total_charged"})

    def snapshot(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT * FROM incident").fetchone()

    def test_boundary_and_controlled_stale_replay(self):
        self.bind()
        self.hold(self.at(9))
        first = self.at(10)
        self.assertEqual(first["review_state"], "RESOLVED_IN_SCOPE")
        self.assertGreater(first["total_charged"], 0)
        again = self.at(19)
        self.assertEqual(again["total_charged"], 0)
        self.assertEqual(again["replay_turns"], again["turns"])
        before = self.snapshot()
        with patch.object(resume, "_turn", wraps=resume._turn) as turn:
            self.hold(self.at(20))
            self.hold(self.at(19))
            turn.assert_not_called()
        self.assertEqual(before, self.snapshot())
        naive = consumer.review(resume.Agent(self.path).turn, "incident")
        self.assertEqual(naive["review_state"], "RESOLVED_IN_SCOPE")
        self.assertEqual(naive["total_charged"], 0)

    def test_publication_and_silent(self):
        self.hold(self.at(9))
        self.bind()
        self.hold(self.at(20))
        resume.publish(self.path, "silent", 2)
        self.hold(self.at(21))
        self.bind(2, 10, 40)
        self.hold(self.at(20))
        answer = self.at(21)
        self.assertEqual(answer["review_state"], "WAIT_FOR_HOST_EVIDENCE")
        self.assertIs(answer["question_packet"]["issued"], False)
        self.assertEqual(self.at(22)["total_charged"], 0)
        resume.revoke(self.path)
        self.hold(self.at(23))
        with self.assertRaises(ValueError):
            self.bind(2, 23, 50)

    def test_invalid_bind_and_identity(self):
        for args in [(True, 1, 2), (2, 1, 2), (1, 2, 2), (1, -1, 2),
                     (1, False, 2), (1, 1, 2**63), (1, 1.0, 2)]:
            with self.assertRaises(ValueError):
                self.bind(*args)
        with self.assertRaises(ValueError):
            fresh.bind(self.path, "other", 1, 10, 20)
        self.bind()
        with self.assertRaises(ValueError):
            self.bind(1, 10, 30)
        for key in ("other", None, [], True):
            self.hold(self.at(12, key))
        self.hold(self.at(20))

    def test_bad_clocks_and_missing_file(self):
        self.bind()
        for value in (True, None, -1, 12.0, float("nan"), "12", 2**63):
            self.hold(self.at(value))
        self.hold(fresh.fresh_review(self.path, "incident",
                                    clock=Mock(side_effect=RuntimeError)))
        absent = self.path.with_name("absent.db")
        self.hold(fresh.fresh_review(absent, "incident"))
        self.assertFalse(absent.exists())

    def test_mid_review_rollback(self):
        self.bind()
        before = self.snapshot()
        for ticks in ([10, 11, RuntimeError()], [11, 12, 11],
                      [12, 13, 14, RuntimeError()], [14, 15, 16, 20]):
            answer = fresh.fresh_review(self.path, "incident",
                                        clock=Mock(side_effect=ticks))
            self.hold(answer)
            self.assertEqual(self.snapshot(), before)
            self.hold(self.at(ticks[1] - 1))
        self.hold(self.at(19))

    def test_swallowed_turn_failure(self):
        self.bind()
        before = self.snapshot()
        original = resume._turn

        def broken(db, obj):
            original(db, obj)
            raise RuntimeError

        with patch.object(resume, "_turn", broken):
            self.hold(self.at(15))
        self.assertEqual(self.snapshot(), before)
        self.hold(self.at(14))

    def cli(self, *extra):
        return subprocess.run([sys.executable, "-B", "-S", fresh.__file__,
                               "--db", str(self.path), "--case-id", "incident",
                               *extra], capture_output=True, timeout=20)

    def test_cli_restart(self):
        self.bind(1, 0, 2**63 - 1)
        first, again = self.cli(), self.cli()
        for run in (first, again):
            self.assertEqual(run.returncode, 0, run.stderr)
            answer = json.loads(run.stdout)
            self.assertIs(answer["action_allowed"], False)
            self.assertEqual(answer["review_state"], "RESOLVED_IN_SCOPE")
        self.assertEqual(answer["total_charged"], 0)
        self.hold(self.at(1))
        for option in ("--clock", "--valid-until", "--revision"):
            self.assertNotEqual(self.cli(option, "1").returncode, 0)
        resume.publish(self.path, "verified", 2)
        self.hold(json.loads(self.cli().stdout))
        self.bind(2, 0, 10)
        self.hold(json.loads(self.cli().stdout))
        self.hold(self.at(9))


if __name__ == "__main__":
    unittest.main()
