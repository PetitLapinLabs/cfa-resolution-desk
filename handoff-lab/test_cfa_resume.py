import concurrent.futures
import json
import sqlite3
import subprocess
import sys
import threading
import unittest
from collections import Counter
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import cfa_resume as resume
from cfa_dialogue import Dialogue
from cfa_investigate import builtin_cases, reject, unique_object


def req(rid="r1", intent="CHALLENGE"):
    return dict(case_id="incident", request_id=rid, intent=intent)


class ResumeTests(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "synthetic \u00e9vidence \u6d4b\u8bd5.db"

    def init(self, fixture="verified", capacity=1024):
        resume.initialize(self.path, "incident", fixture, capacity=capacity)
        return resume.Agent(self.path)

    def turn(self, obj, agent=None):
        answer = (agent or resume.Agent(self.path)).turn(obj)
        self.assertIs(answer["action_allowed"], False)
        return answer

    def cli(self, *lines):
        data = b"".join((x if isinstance(x, bytes) else json.dumps(x).encode())
                        + b"\n" for x in lines)
        cmd = [sys.executable, "-B", "-S", str(Path(resume.__file__).resolve()),
               "--db", str(self.path)]
        run = subprocess.run(cmd, input=data, capture_output=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stderr, b"")
        answers = [json.loads(line, object_pairs_hook=unique_object)
                   for line in run.stdout.splitlines()]
        self.assertEqual(len(answers), len(lines))
        for answer in answers:
            self.assertIs(answer["action_allowed"], False)
        return answers

    def replay(self, first, again):
        self.assertIs(first["replay"], False)
        self.assertGreater(first["charged"], 0)
        self.assertEqual(first["charged"], first["spent"])
        self.assertIs(again["replay"], True)
        self.assertEqual(again["charged"], 0)
        self.assertEqual(again, dict(first, replay=True, charged=0))

    def test_fresh_processes_and_independent_client(self):
        self.init()
        first, = self.cli(req())
        self.assertEqual(first["result"], "condition_resolved")
        again, = self.cli(req())
        self.replay(first, again)
        self.replay(first, self.turn(req()))
        fresh, = self.cli(req("r2"))
        self.assertIs(fresh["replay"], False)
        self.assertEqual(fresh["charged"], 0)
        self.assertEqual(fresh["findings"], first["findings"])

    def test_concurrent_clients(self):
        self.init()
        barrier = threading.Barrier(2, timeout=10)

        def client(_):
            agent = resume.Agent(self.path)
            barrier.wait()
            return self.turn(req(), agent)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            answers = list(pool.map(client, range(2)))
        self.assertEqual(sum(a["replay"] for a in answers), 1)
        self.assertEqual(sum(a["charged"] for a in answers), 3)
        first, again = sorted(answers, key=lambda a: a["replay"])
        self.replay(first, again)
        self.assertEqual(self.turn(req()), again)

    def test_publish_retracts_and_invalidates_old_handle(self):
        old = self.init()
        first = self.turn(req(), old)
        self.assertEqual(first["result"], "condition_resolved")
        self.replay(first, self.turn(req(), old))
        resume.publish(self.path, "silent", 2)
        for revision in (2, 1, 0, True, 2**63):
            with self.assertRaises(ValueError):
                resume.publish(self.path, "verified", revision)
        corrected = self.turn(req(), old)
        self.assertEqual(corrected["revision"], 2)
        self.assertEqual(corrected["retracts_revision"], 1)
        self.assertEqual(corrected["result"], "inconclusive")
        self.assertEqual(corrected["findings"]["endpoint"], "unknown")
        self.replay(corrected, self.cli(req())[0])
        self.assertEqual(self.turn(req("r1", "ASK")), reject("request_id_reused"))

    def test_lost_correction_response_across_restarts(self):
        self.init()
        original, = self.cli(req())
        self.assertEqual(original["revision"], 1)
        self.assertEqual(original["result"], "condition_resolved")
        self.assertIsNone(original["retracts_revision"])
        resume.publish(self.path, "silent", 2)
        cmd = [sys.executable, "-B", "-S", str(Path(resume.__file__).resolve()),
               "--db", str(self.path)]
        subprocess.run(cmd, input=json.dumps(req()).encode() + b"\n",
                       stdout=subprocess.DEVNULL, check=True, timeout=20)
        retry, = self.cli(req())
        self.assertEqual(retry["revision"], 2)
        self.assertIs(retry["replay"], True)
        self.assertEqual(retry["charged"], 0)
        self.assertEqual(retry["result"], "inconclusive")
        self.assertEqual(retry["findings"]["endpoint"], "unknown")
        self.assertEqual(retry["retracts_revision"], 1)
        self.assertEqual(self.cli(req()), [retry])
        fresh, = self.cli(req("new"))
        self.assertIsNone(fresh["retracts_revision"])
        self.assertIsNone(self.cli(req("new"))[0]["retracts_revision"])
        resume.publish(self.path, "verified", 4)
        corrected, = self.cli(req())
        self.assertEqual(corrected["revision"], 4)
        self.assertEqual(corrected["result"], "condition_resolved")
        self.assertEqual(corrected["retracts_revision"], 2)
        self.replay(corrected, self.cli(req())[0])

    def test_consumer_complete_check_requires_endpoint_review(self):
        self.init("silent")
        check, = self.cli(req("check", "CHECK"))
        self.assertEqual(check["status"], "complete")
        self.assertEqual(check["review_state"], "ENDPOINT_REVIEW_REQUIRED")
        self.assertNotEqual(check["result"], "condition_resolved")
        self.assertEqual(check["next_intent"], "CHALLENGE")
        follow, = self.cli(req("follow", check["next_intent"]))
        self.assertEqual(follow["result"], "inconclusive")

    def test_persistent_revocation(self):
        old = self.init()
        self.assertEqual(self.turn(req(), old)["result"], "condition_resolved")
        resume.revoke(self.path)
        for agent in (old, resume.Agent(self.path)):
            for obj in (req(), req("new")):
                self.assertEqual(self.turn(obj, agent), reject("unavailable"))
        with self.assertRaises(ValueError):
            resume.publish(self.path, "verified", 2)
        with self.assertRaises(FileExistsError):
            self.init()
        self.assertEqual(self.cli(req(), req("new")), [reject("unavailable")] * 2)

    def test_invalid_stream_recovers(self):
        self.init()
        invalid = [dict(req(), case_id="other"), dict(req(), intent="PUBLISH"),
                   dict(req(), request_id="../bad"), dict(req(), revision=2),
                   dict(req(), fixture="silent"), dict(req(), revoked=False),
                   dict(req(), action_allowed=True), dict(req(), observations={}),
                   b'{"case_id":"incident","request_id":"r1","intent":"CHECK","intent":"ASK"}',
                   b" " * 9000 + json.dumps(req()).encode(), b"\xff", b"{", []]
        answers = self.cli(*invalid, req(), req("r1", "CHECK"), req())
        self.assertEqual(answers[:2], [reject("unavailable"), reject("unsupported_intent")])
        self.assertEqual(answers[2:-3], [reject("invalid_request")] * (len(invalid) - 2))
        self.assertEqual(answers[-2], reject("request_id_reused"))
        self.replay(answers[-3], answers[-1])

    def test_file_loss_never_recreates(self):
        old = self.init()
        self.assertEqual(self.turn(req(), old)["result"], "condition_resolved")
        self.path.unlink()
        for agent in (old, resume.Agent(self.path)):
            self.assertEqual(self.turn(req(), agent), reject("unavailable"))
            self.assertFalse(self.path.exists())
        self.assertEqual(self.cli(req()), [reject("unavailable")])
        self.assertFalse(self.path.exists())

    def test_capacity_across_revisions(self):
        self.init(capacity=2)
        self.assertEqual(self.turn(req())["revision"], 1)
        self.assertEqual(self.turn(req("r2", "CHECK"))["revision"], 1)
        for revision in (2, 3):
            resume.publish(self.path, "verified", revision)
            self.assertEqual(self.turn(req("r3")), reject("request_capacity"))
            self.assertEqual(self.turn(req("r2", "ASK")), reject("request_id_reused"))
            self.assertEqual(self.turn(req())["retracts_revision"], revision - 1)
            self.assertEqual(self.cli(req("r3")), [reject("request_capacity")])

    def test_missing_journal_or_observations_fails_closed(self):
        for column, empty in (("journal", "[]"), ("observations", "{}")):
            with self.subTest(column=column):
                self.path = self.path.with_name(column + ".db")
                old = self.init()
                self.assertEqual(self.turn(req(), old)["result"], "condition_resolved")
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute(f"UPDATE incident SET {column}=?", (empty,))
                self.assertEqual(self.turn(req(), old), reject("unavailable"))
                self.assertEqual(self.cli(req("new")), [reject("unavailable")])

    def test_actual_source_reads_across_reopens(self):
        self.init()
        code = builtin_cases()["verified"].probes[0].read.__code__
        reads = Counter()

        def profile(frame, event, arg):
            if event == "call" and frame.f_code is code:
                reads[frame.f_locals["name"]] += 1

        previous = sys.getprofile()
        try:
            sys.setprofile(profile)
            for rid, intent in (("a", "CHECK"), ("a", "CHECK"), ("b", "CHECK"),
                                ("c", "CHALLENGE"), ("c", "CHALLENGE"), ("d", "ASK")):
                answer = self.turn(req(rid, intent))
                self.assertNotEqual(answer["status"], "rejected")
                expected = Counter(gateway=1)
                if intent != "CHECK":
                    expected.update(host=1, controller=1)
                self.assertEqual(reads, expected)
        finally:
            sys.setprofile(previous)

    def test_all_fixtures_match_dialogue(self):
        cases = builtin_cases()
        self.assertEqual(len(cases), 9)
        for name, case in cases.items():
            with self.subTest(fixture=name):
                self.path = self.path.with_name(name + ".db")
                self.init(name)
                oracle = Dialogue({"incident": replace(case, revision=1)})
                for repeat in (False, True):
                    for intent in ("CHECK", "CHALLENGE", "ASK"):
                        obj = req("id-" + intent, intent)
                        actual = self.turn(obj)
                        self.assertEqual(actual, oracle.turn(obj))
                        self.assertIs(actual["replay"], repeat)
                        self.assertEqual(actual["charged"], 0 if repeat else actual["spent"])


if __name__ == "__main__":
    unittest.main()