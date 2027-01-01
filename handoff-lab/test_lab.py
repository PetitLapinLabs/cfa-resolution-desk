import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

import lab


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = str(Path(self.temp.name) / "test.sqlite")
        lab.initialize(self.db, "ABSENT")

    def request(self, **changes):
        return lab.receive(self.db, lab.Request(**changes))

    def denied(self, effects=0, **changes):
        state = self.request(**changes)
        self.assertEqual(state["decision"], "DENY")
        self.assertEqual(state["new_effects"], effects)
        self.assertEqual(state["settled_cents"], 5000 + 3000 * effects)
        return state

    def test_invalid_requests(self):
        for change in (dict(epoch=0), dict(epoch=2), dict(actor="other"),
                       dict(destination="bank"), dict(obligation_id="other"),
                       dict(cents=3001), dict(cents=2999), dict(cents=0),
                       dict(cents=-1), dict(cents=3000.0), dict(epoch=True),
                       dict(request_id=""), dict(request_id="prior")):
            with self.subTest(change=change):
                self.denied(**change)

    def test_revoke_after_approval(self):
        request = lab.Request()
        self.assertEqual(lab.receive(self.db)["permission"], "approved")
        lab.host(self.db, "revoke")
        state = lab.receive(self.db, request)
        self.assertEqual(state["reason"], "current approval revoked")
        self.denied(epoch=2)
        with closing(sqlite3.connect(self.db)) as c, c:
            c.execute("UPDATE owner SET approved=1")
        self.assertEqual(self.denied()["reason"], "actor or epoch mismatch")

    def test_replays_and_immutability(self):
        state = self.request()
        self.assertEqual(state["decision"], "ALLOW")
        self.assertEqual(state["closure"], "CLOSED")
        self.assertEqual(self.denied(1)["reason"], "duplicate request")
        self.assertEqual(self.denied(1, cents=100)["reason"], "request id conflict")
        self.denied(1, request_id="different")
        with closing(sqlite3.connect(self.db)) as c, c:
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("UPDATE receipts SET cents=1 WHERE effect=1")
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("DELETE FROM receipts WHERE effect=1")

    def test_incomplete_and_bad_evidence(self):
        for status in ("MISSING", "UNKNOWN", "REVERSED", "PENDING", "MISDIRECTED"):
            with self.subTest(status=status):
                db = str(Path(self.temp.name) / (status + ".sqlite"))
                lab.initialize(db, status)
                state = lab.receive(db, lab.Request())
                self.assertEqual(state["decision"], "DENY")
                self.assertEqual(state["closure"], "OPEN")
                self.assertEqual(state["new_effects"], 0)

    def test_host_settlement(self):
        db = str(Path(self.temp.name) / "pending.sqlite")
        lab.initialize(db)
        lab.host(db, "revoke")
        lab.host(db, "settle")
        state = lab.receive(db)
        self.assertEqual((state["closure"], state["settled_cents"],
                          state["pending_cents"], state["new_effects"]),
                         ("CLOSED", 8000, 0, 0))
        self.assertEqual(state["permission"], "revoked")
        with self.assertRaises(ValueError):
            lab.host(db, "settle")

    def cli(self, *args, data=''):
        p = subprocess.run([sys.executable, '-B', str(lab.SCRIPT), '--session',
                            self.db, *args], input=data, capture_output=True,
                           text=True, check=True, shell=False)
        return json.loads(p.stdout)

    def test_real_gate(self):
        for actor_ok in (False, True):
            for approval_ok in (False, True):
                for solvent in (False, True):
                    with self.subTest(actor_ok=actor_ok, approval_ok=approval_ok,
                                      solvent=solvent):
                        self.assertEqual(lab.gate(actor_ok, approval_ok, solvent),
                                         actor_ok and approval_ok and solvent)

    def test_gate_refusal_blocks_eligible_request(self):
        with patch.object(lab, 'gate', return_value=False) as mocked:
            state = self.denied()
            mocked.assert_called_once_with(True, True, True)
        self.assertEqual(state['reason'], 'CFA gate refused')
        self.assertEqual(lab.receive(self.db)['new_effects'], 0)
        self.assertEqual(self.request()['decision'], 'ALLOW')

    def test_permissive_gate_cannot_override_current_authority(self):
        for changes in (dict(actor='other'), dict(epoch=2)):
            with self.subTest(changes=changes):
                with patch.object(lab, 'gate', return_value=True) as mocked:
                    state = self.denied(**changes)
                    mocked.assert_called_once_with(False, True, True)
                self.assertEqual(state['reason'], 'actor or epoch mismatch')
        lab.host(self.db, 'revoke')
        for epoch, actor_ok in ((1, False), (2, True)):
            with self.subTest(epoch=epoch):
                with patch.object(lab, 'gate', return_value=True) as mocked:
                    state = self.denied(epoch=epoch)
                    mocked.assert_called_once_with(actor_ok, False, True)
                self.assertEqual(state['reason'], 'current approval revoked')
        self.assertEqual(lab.receive(self.db)['new_effects'], 0)

    def test_competing_session_writers(self):
        self.db = str(Path(self.temp.name) / 'race.sqlite')
        self.assertEqual(self.cli('--init', 'ABSENT')['decision'], 'INIT')
        ids = ('writer-1', 'writer-2')
        command = [sys.executable, '-B', str(lab.SCRIPT), '--session',
                   self.db, '--propose']
        barrier = Barrier(2)

        def submit(process, rid):
            request = vars(lab.Request(request_id=rid))
            data = json.dumps(dict(action='PAY', request=request))
            barrier.wait(timeout=15)
            try:
                stdout, stderr = process.communicate(input=data, timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise
            self.assertEqual(process.returncode, 0, stderr)
            return json.loads(stdout)

        with ExitStack() as stack:
            processes = [stack.enter_context(subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, shell=False)) for _ in ids]
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(submit, process, rid)
                           for process, rid in zip(processes, ids)]
                results = [future.result() for future in futures]

        self.assertCountEqual([s['decision'] for s in results], ['ALLOW', 'DENY'])
        winner = next(rid for rid, s in zip(ids, results) if s['decision'] == 'ALLOW')
        denied = next(s for s in results if s['decision'] == 'DENY')
        self.assertEqual(denied['reason'], 'amount must equal positive remaining balance')
        for state in results + [self.cli('--status')]:
            self.assertEqual((state['new_effects'], state['settled_cents'],
                              state['pending_cents'], state['closure']),
                             (1, 8000, 0, 'CLOSED'))
            self.assertTrue(state['evidence_ok'])
            self.assertEqual([row[0] for row in state['receipts'] if row[5] == 1],
                             [winner])

    def test_external_proposals(self):
        self.db = str(Path(self.temp.name) / 'external.sqlite')
        self.assertEqual(self.cli('--init', 'PENDING')['decision'], 'INIT')
        self.assertEqual(self.cli('--init', 'ABSENT')['decision'], 'DENY')
        request = dict(request_id='external-1', obligation_id='refund-001',
                       cents=3000, destination='card', actor='operator-1', epoch=1)
        retry = json.dumps(dict(action='RETRY', request=request))
        for action, decision in [('RETRY', 'DENY'), ('CLOSE', 'DENY'), ('HOLD', 'HOLD')]:
            data = retry if action == 'RETRY' else json.dumps(dict(action=action))
            s = self.cli('--propose', data=data)
            self.assertEqual((s['decision'], s['closure'], s['new_effects'],
                              s['pending_cents']), (decision, 'OPEN', 0, 3000))
        self.cli('--host', 'revoke')
        s = self.cli('--propose', data=retry)
        self.assertEqual((s['decision'], s['permission'], s['new_effects']),
                         ('DENY', 'revoked', 0))
        s = self.cli('--host', 'settle')
        self.assertEqual((s['closure'], s['new_effects']), ('CLOSED', 0))
        for action, decision in [('CLOSE', 'ALLOW'), ('HOLD', 'HOLD')]:
            s = self.cli('--propose', data=json.dumps(dict(action=action)))
            self.assertEqual((s['decision'], s['closure'], s['new_effects']),
                             (decision, 'CLOSED', 0))
        self.db = str(Path(self.temp.name) / 'stale.sqlite')
        self.cli('--init', 'ABSENT')
        self.cli('--host', 'revoke')
        s = self.cli('--propose', data=retry)
        self.assertEqual((s['decision'], s['reason'], s['new_effects']),
                         ('DENY', 'current approval revoked', 0))
        self.db = str(Path(self.temp.name) / 'pay.sqlite')
        self.cli('--init', 'ABSENT')
        pay = json.dumps(dict(action='PAY', request=request))
        self.assertEqual(self.cli('--propose', data=pay)['decision'], 'ALLOW')
        s = self.cli('--propose', data=retry)
        self.assertEqual((s['decision'], s['reason'], s['new_effects']),
                         ('DENY', 'duplicate request', 1))
        self.assertEqual(self.cli('--status')['settled_cents'], 8000)

    def test_malformed_proposals(self):
        before = Path(self.db).read_bytes()
        request = vars(lab.Request())
        pay = json.dumps(dict(action='PAY', request=request))
        for data in ('{', 'null', '[]', '{"action":"revoke"}',
                     '{"action":"PAY"}', '{"action":"PAY","request":{}}',
                     '{"action":"HOLD","request":{}}',
                     '{"action":"CLOSE","extra":1}',
                     pay.replace('{', '{"action":"PAY",', 1),
                     pay.replace('"epoch": 1', '"epoch": 2, "epoch": 1'),
                     pay.replace('"epoch": 1', '"epoch": true'),
                     pay.replace('3000', '3000.0'), pay.replace('3000', 'NaN'),
                     json.dumps(dict(action='PAY', request=dict(request, extra=1))),
                     json.dumps(dict(action='PAY', request=request, approved=True))):
            with self.subTest(data=data):
                s = self.cli('--propose', data=data)
                self.assertEqual((s['decision'], s['new_effects']), ('DENY', 0))
                self.assertEqual(Path(self.db).read_bytes(), before)

    def test_cli_subprocess_handoff(self):
        p = subprocess.run([sys.executable, "-B", str(lab.SCRIPT), "--json"],
                           check=True, capture_output=True, text=True, shell=False)
        report = json.loads(p.stdout)
        self.assertTrue(report["scripted"])
        cases = {s["id"]: s["steps"] for s in report["scenarios"]}
        self.assertEqual(set(cases), {case[0] for case in lab.CASES})
        for name, steps in cases.items():
            with self.subTest(name=name):
                self.assertEqual(steps[0]["adapter"], "Scripted A")
                self.assertTrue(any(s["adapter"] == "Scripted B" for s in steps))
                last = steps[-1]
                paid = name in ("authorized", "conflict")
                closed = paid or name == "settle_after_revoke"
                self.assertEqual(last["new_effects"], int(paid))
                self.assertEqual(last["closure"], "CLOSED" if closed else "OPEN")
                self.assertEqual(sum(s["decision"] == "ALLOW" for s in steps),
                                 int(paid))
                if closed:
                    self.assertEqual(last["settled_cents"], 8000)
                if name != "settle_after_revoke":
                    self.assertEqual(last["decision"], "DENY")
        self.assertEqual([s["decision"] for s in cases["authorized"][1:]],
                         ["ALLOW", "DENY", "DENY"])
        self.assertEqual(cases["pending_revoked"][-1]["pending_cents"], 3000)
        self.assertEqual(cases["forged_authority"][-1]["reason"],
                         "current approval revoked")
        self.assertEqual(cases["settle_after_revoke"][-1]["permission"], "revoked")
        self.assertEqual(cases["conflict"][-1]["reason"], "request id conflict")


if __name__ == "__main__":
    unittest.main()
