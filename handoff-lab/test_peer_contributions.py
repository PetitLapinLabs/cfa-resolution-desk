import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

import cfa_dialogue as dialogue
import cfa_hypothesis as hypothesis


ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "52820066235": {"rate": None, "reason": "UNMATCHED_IDENTITIES"},
    "52758330196": {"rate": None, "reason": "NO_INITIAL_FAILURES"},
}


def cli(script, mode, records=()):
    data = b"".join(json.dumps(record).encode("utf-8") + b"\n" for record in records)
    proc = subprocess.run(
        [sys.executable, "-B", str(ROOT / script), mode],
        input=data, capture_output=True, check=True, timeout=15,
    )
    if mode == "--jsonl":
        return [json.loads(line) for line in proc.stdout.splitlines()]
    return json.loads(proc.stdout)


def request(case, intent):
    return {"case_id": case, "request_id": case + "-" + intent, "intent": intent}


class ReviewTests(unittest.TestCase):
    def test_all_cases_jsonl(self):
        cases = list(dialogue.builtin_cases())
        self.assertEqual(len(cases), 9)
        intents = ("CHECK", "CHALLENGE", "ASK")
        records = []
        for case in cases:
            for intent in intents:
                obj = request(case, intent)
                records.extend((obj, obj))
        rows = cli("cfa_dialogue.py", "--jsonl", records)
        self.assertEqual(len(rows), len(records))
        by_case = {case: {} for case in cases}
        for obj, first, replay in zip(records[::2], rows[::2], rows[1::2]):
            self.assertEqual(first["intent"], obj["intent"])
            self.assertEqual(first["case_id"], obj["case_id"])
            self.assertIs(first["action_allowed"], False)
            self.assertIs(first["replay"], False)
            self.assertEqual(first["charged"], first["spent"])
            self.assertEqual(replay, dict(first, replay=True, charged=0))
            by_case[obj["case_id"]][obj["intent"]] = first

        terminals = set()
        for case, turns in by_case.items():
            with self.subTest(case=case):
                check, challenge, ask = (turns[i] for i in intents)
                net = check["findings"]["network"]
                if net == "blocked":
                    self.assertEqual(check["next_intent"], "CHALLENGE")
                    self.assertEqual(check["review_state"], "ENDPOINT_REVIEW_REQUIRED")
                elif net == "access":
                    self.assertIsNone(check["next_intent"])
                    self.assertEqual(check["review_state"], "REFER_OBSERVED_ACCESS")
                else:
                    self.assertEqual(check["next_intent"], "ASK")
                    self.assertEqual(check["review_state"], "QUESTION_NEEDED")

                findings = challenge["findings"]
                if findings["network"] == "access":
                    decisive = "REFER_OBSERVED_ACCESS"
                elif findings["network"] == "blocked" and findings["endpoint"] == "active":
                    decisive = "REFER_ACTIVE_ENDPOINT"
                elif findings["network"] == "blocked" and findings["endpoint"] == "resolved":
                    decisive = "RESOLVED_IN_SCOPE"
                else:
                    decisive = None
                self.assertEqual(challenge["next_intent"], None if decisive else "ASK")
                self.assertEqual(challenge["review_state"], decisive or "QUESTION_NEEDED")
                self.assertIsNone(ask["next_intent"])
                self.assertIs(ask["question_packet"]["issued"], False)
                self.assertEqual(ask["review_state"], decisive or "WAIT_FOR_HOST_EVIDENCE")
                self.assertEqual(ask["investigation_result"], challenge["result"])

                intent = "CHECK"
                seen = set()
                while intent is not None:
                    self.assertNotIn(intent, seen)
                    seen.add(intent)
                    self.assertLessEqual(len(seen), 3)
                    turn = turns[intent]
                    intent = turn["next_intent"]
                terminals.add(turn["review_state"])
                self.assertIn(turn["review_state"], {
                    "REFER_OBSERVED_ACCESS", "REFER_ACTIVE_ENDPOINT",
                    "RESOLVED_IN_SCOPE", "WAIT_FOR_HOST_EVIDENCE",
                })
        self.assertEqual(terminals, {
            "REFER_OBSERVED_ACCESS", "REFER_ACTIVE_ENDPOINT",
            "RESOLVED_IN_SCOPE", "WAIT_FOR_HOST_EVIDENCE",
        })
        for case in ("silent", "verified"):
            check = by_case[case]["CHECK"]
            self.assertEqual(check["status"], "complete")
            self.assertEqual(check["missing"], [])
            self.assertIsNone(check["next_check"])
            self.assertEqual(check["next_intent"], "CHALLENGE")
        self.assertEqual(by_case["silent"]["CHALLENGE"]["next_intent"], "ASK")
        self.assertEqual(by_case["verified"]["CHALLENGE"]["review_state"], "RESOLVED_IN_SCOPE")

    def test_uncertainty_and_conflict(self):
        for network, endpoint in (("unknown", "not_checked"), ("conflict", "not_checked"),
                                  ("blocked", "unknown"), ("blocked", "conflict"),
                                  ("blocked", "not_checked")):
            answer = {"findings": {"network": network, "endpoint": endpoint}}
            with self.subTest(network=network, endpoint=endpoint):
                if network != "blocked":
                    self.assertEqual(dialogue.review_route("CHECK", answer), ("ASK", "QUESTION_NEEDED"))
                self.assertEqual(dialogue.review_route("CHALLENGE", answer), ("ASK", "QUESTION_NEEDED"))
                self.assertEqual(dialogue.review_route("ASK", answer), (None, "WAIT_FOR_HOST_EVIDENCE"))

    def test_revision_and_rejection(self):
        session = dialogue.Dialogue()
        obj = request("verified", "CHALLENGE")
        before = session.turn(obj)
        self.assertEqual(before["review_state"], "RESOLVED_IN_SCOPE")
        silent = dialogue.builtin_cases()["silent"]
        session.publish("verified", dialogue.Case(2, silent.budget, silent.probes))
        after = session.turn(obj)
        self.assertEqual(after["next_intent"], "ASK")
        self.assertEqual(after["retracts_revision"], before["revision"])
        self.assertEqual(after["charged"], after["spent"])
        self.assertEqual(after["current_revision_spent"], after["revision_spent"])
        self.assertEqual(session.turn(obj), dict(after, retracts_revision=None, replay=True, charged=0))
        self.assertEqual(session.turn(dict(obj, intent="ASK")), dialogue.reject("request_id_reused"))
        self.assertEqual(session.turn(dict(obj, next_intent="ASK")), dialogue.reject("invalid_request"))


class HypothesisTests(unittest.TestCase):
    def test_facts_and_admission_jsonl(self):
        packet = cli("cfa_hypothesis.py", "--facts")
        self.assertEqual(packet["failed_job_recovery"], EXPECTED)
        self.assertNotIn("failed_job_recovery", packet["proposal_schema"])
        good = hypothesis.demo()["hypothesis"]
        false_claim = dict(good, idea="Both runs recovered 100 percent because green.")
        bad = [
            dict(good, refs=[good["refs"][0]] * 2),
            dict(good, refs=[good["refs"][0], "unknown"]),
            dict(good, refs=[]),
            dict(good, metric=" "),
            dict(good, failed_job_recovery={good["refs"][0]: {"rate": "1"}}),
            dict(good, failed_job_recovery=EXPECTED),
            dict(good, jobs=[]),
            dict(good, authorized=True),
        ]
        rows = cli("cfa_hypothesis.py", "--jsonl", [false_claim, good, *bad, good])
        self.assertEqual(len(rows), len(bad) + 3)
        for row, obj in ((rows[0], false_claim), (rows[1], good), (rows[-1], good)):
            self.assertTrue(row["accepted"] and row["references_valid"])
            self.assertEqual(row["failed_job_recovery"], EXPECTED)
            self.assertEqual(row["hypothesis"], obj)
            self.assertEqual(row["entailment"], "not assessed")
            self.assertEqual(row["status"], "untrusted conjecture")
            self.assertIs(row["authorized"], False)
            self.assertIs(row["confirmed"], False)
        for row in rows[2:-1]:
            self.assertIs(row["accepted"], False)
            self.assertIs(row["authorized"], False)
            self.assertNotIn("hypothesis", row)
        packet = hypothesis.facts()
        packet["failed_job_recovery"].clear()
        self.assertEqual(hypothesis.facts()["failed_job_recovery"], EXPECTED)


def matched_run():
    return {
        "attempt": 2, "total": 6,
        "split": {
            "1": {"n": 3, "failed": 2, "success": 1, "other": 0, "jobs": [
                {"stable_key": "A", "outcome": "failed"},
                {"stable_key": "a", "outcome": "failed"},
                {"stable_key": "C", "outcome": "success"},
            ]},
            "2": {"n": 3, "failed": 1, "success": 2, "other": 0, "jobs": [
                {"stable_key": "C", "outcome": "success"},
                {"stable_key": "a", "outcome": "failed"},
                {"stable_key": "A", "outcome": "success"},
            ]},
        },
    }


class RecoveryTests(unittest.TestCase):
    def test_matched_controls(self):
        run = matched_run()
        original = copy.deepcopy(run)
        self.assertEqual(hypothesis.failed_job_recovery(run), {"rate": 0.5, "reason": "MATCHED_IDENTITIES"})
        self.assertEqual(run, original)
        final = run["split"]["2"]
        for outcome, rate in (("failed", 0.0), ("success", 1.0)):
            for job in final["jobs"][1:]:
                job["outcome"] = outcome
            final.update(failed=2 if rate == 0 else 0, success=1 if rate == 0 else 3)
            self.assertEqual(hypothesis.failed_job_recovery(run)["rate"], rate)

    def test_invalid_controls(self):
        def change(path, value):
            run = matched_run()
            target = run
            for part in path[:-1]:
                target = target[part]
            target[path[-1]] = value
            return run

        for path, value in [
            (("attempt",), True), (("attempt",), 3), (("total",), 6.0),
            (("total",), 5), (("total",), False),
            (("split", "1", "n"), 3.0), (("split", "1", "failed"), -1),
            (("split", "1", "success"), True), (("split", "2", "other"), False),
            (("split", "2", "failed"), 2), (("split", "1", "jobs"), []),
            (("split", "2", "jobs"), None),
            (("split", "1", "jobs", 0, "stable_key"), "a"),
            (("split", "2", "jobs", 0, "stable_key"), "A"),
            (("split", "2", "jobs", 2, "stable_key"), "missing"),
            (("split", "1", "jobs", 0, "stable_key"), ""),
            (("split", "1", "jobs", 0, "stable_key"), " A "),
            (("split", "1", "jobs", 0, "stable_key"), True),
            (("split", "2", "jobs", 1, "outcome"), "success"),
            (("split", "2", "jobs", 1, "outcome"), "running"),
            (("split", "2", "jobs", 1), {"name": "a", "outcome": "failed"}),
        ]:
            with self.subTest(path=path, value=value):
                self.assertIsNone(hypothesis.failed_job_recovery(change(path, value))["rate"])
        for attempt in ("1", "2"):
            run = matched_run()
            del run["split"][attempt]["jobs"]
            self.assertEqual(hypothesis.failed_job_recovery(run)["reason"], "UNMATCHED_IDENTITIES")
            run = matched_run()
            del run["split"][attempt]["other"]
            self.assertIsNone(hypothesis.failed_job_recovery(run)["rate"])
        run = matched_run()
        run["split"]["2"].update(failed=0, other=1)
        run["split"]["2"]["jobs"][1]["outcome"] = "other"
        self.assertEqual(hypothesis.failed_job_recovery(run), {"rate": None, "reason": "NONFINAL_OUTCOMES"})
        run = matched_run()
        run["split"]["1"].update(failed=-1, success=4)
        self.assertEqual(hypothesis.failed_job_recovery(run)["reason"], "INVALID_EVIDENCE")


class ReviewCliTests(unittest.TestCase):
    def test_review_all_cases(self):
        cases = dialogue.builtin_cases()
        self.assertEqual(len(cases), 9)
        for case in cases:
            with self.subTest(case=case):
                proc = subprocess.run(
                    [sys.executable, '-B', str(ROOT / 'cfa_dialogue.py'), '--review', case],
                    input=b'', capture_output=True, check=True, timeout=15)
                report = json.loads(proc.stdout)
                session = dialogue.Dialogue()
                intent, expected = 'CHECK', []
                while intent is not None:
                    self.assertLess(len(expected), 3)
                    turn = session.turn(request(case, intent))
                    expected.append({k: turn[k] for k in (
                        'intent', 'status', 'review_state', 'next_intent', 'refs', 'charged')})
                    intent = turn['next_intent']
                self.assertEqual(report['case_id'], case)
                self.assertEqual(report['trace'], expected)
                self.assertEqual(report['total_charged'], sum(t['charged'] for t in expected))
                self.assertEqual(report['review_state'], turn['review_state'])
                self.assertIsNone(report['next_intent'])
                self.assertIs(report['action_allowed'], False)
                self.assertEqual(report['missing'], turn['missing'])
                self.assertEqual(report['does_not_imply'], dialogue.describe(turn)[2])
                self.assertEqual(report.get('question_packet'), turn.get('question_packet'))
                if 'question_packet' in report:
                    self.assertIs(report['question_packet']['issued'], False)
                self.assertNotIn('probes', report)
                if case == 'silent':
                    self.assertEqual([t['intent'] for t in expected], ['CHECK', 'CHALLENGE', 'ASK'])
                    self.assertEqual(report['review_state'], 'WAIT_FOR_HOST_EVIDENCE')

    def test_review_fails_closed(self):
        from io import StringIO
        from unittest.mock import patch

        first = dialogue.Dialogue().turn(request('silent', 'CHECK'))
        bad = [None, {}, dialogue.reject('investigation_error'), RuntimeError('failed'),
               dict(first, status='error'), dict(first, charged=True),
               dict(first, action_allowed=True), dict(first, next_intent='CHECK'),
               dict(first, next_intent='SEND'), dict(first, next_intent=[]),
               dict(first, next_intent=None, review_state='RESOLVED_IN_SCOPE')]
        for reply in bad:
            with self.subTest(reply=reply), patch.object(dialogue.Dialogue, 'turn', side_effect=[reply]) as turn, \
                    patch.object(sys, 'argv', ['cfa_dialogue.py', '--review', 'silent']), \
                    patch.object(sys, 'stdout', new_callable=StringIO) as out, \
                    patch.object(sys, 'stderr', new_callable=StringIO) as err:
                with self.assertRaises(SystemExit) as failure:
                    dialogue.main()
                self.assertNotEqual(failure.exception.code, 0)
                self.assertEqual(out.getvalue(), '')
                self.assertIn('review failed', err.getvalue())
                turn.assert_called_once_with(request('silent', 'CHECK'))



if __name__ == "__main__":
    unittest.main()
