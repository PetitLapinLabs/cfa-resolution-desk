import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import lab
import relay


class RelayTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def cli(self, *args, code=0):
        p = relay.worker(self.root, *args)
        self.assertEqual(p.returncode, code, p.stderr or p.stdout)
        return json.loads(p.stdout) if p.stdout else None

    def init(self, fixture="normal"):
        self.cli("--init", "--fixture", fixture)

    def test_crash_revoke_reconcile(self):
        self.init()
        self.assertEqual(self.cli("--status")["lookup"], "ABSENT")
        self.assertIsNone(self.cli("--send", "--crash", code=73))
        s = self.cli("--status")
        self.assertEqual(s["state"], "INFLIGHT")
        self.assertEqual(s["processor"]["settled"], 8000)
        self.assertEqual(s["processor"]["effects"], 1)
        self.assertEqual(self.cli("--send")["send"], "REFUSED")
        self.assertEqual(relay.process(self.root, *relay.GRANT), "DENIED")
        self.assertEqual(relay.process(self.root, *relay.GRANT[:-1], "new"),
                         "DENIED")
        self.assertEqual(self.cli("--revoke"), {"epoch": 2, "approved": 0})
        before = self.cli("--status")["processor"]
        result = self.cli("--reconcile")
        self.assertEqual(result["state"], "CLOSED")
        self.assertEqual(result["processor"], before)
        self.assertEqual(before["pending"], 0)
        self.assertEqual([r[2] for r in before["receipts"]], ["card", "card"])
        self.assertEqual(self.cli("--send")["send"], "REFUSED")
        self.assertEqual(self.cli("--status")["processor"], before)

    def test_missing_processor(self):
        self.init()
        self.cli("--send", "--crash", code=73)
        path = self.root / "processor.sqlite"
        saved = path.rename(self.root / "offline.sqlite")
        for action in ("--reconcile", "--status"):
            result = self.cli(action)
            self.assertEqual(result["state"], "UNKNOWN")
            self.assertEqual(result["lookup"], "UNKNOWN")
            self.assertIsNone(result["processor"])
            self.assertFalse(path.exists())
        self.assertEqual(self.cli("--send")["send"], "REFUSED")
        saved.rename(path)
        self.assertEqual(self.cli("--reconcile")["state"], "CLOSED")

    def test_unavailable_send(self):
        self.init()
        path = self.root / "processor.sqlite"
        saved = path.rename(self.root / "offline.sqlite")
        self.assertEqual(self.cli("--send")["state"], "UNKNOWN")
        self.assertFalse(path.exists())
        saved.rename(path)
        self.assertEqual(self.cli("--send")["send"], "REFUSED")
        self.assertEqual(self.cli("--status")["processor"]["effects"], 0)

    def test_malformed(self):
        self.init()
        path = self.root / "processor.sqlite"
        path.rename(self.root / "saved.sqlite")
        path.write_bytes(b"invalid sqlite database")
        self.assertEqual(self.cli("--reconcile")["state"], "UNKNOWN")

    def test_wrong_destination(self):
        self.init("wrong")
        result = self.cli("--reconcile")
        self.assertEqual(result["processor"]["settled"], 8000)
        self.assertEqual(result["lookup"], "UNKNOWN")
        self.assertEqual(result["state"], "UNKNOWN")

    def test_pending(self):
        self.init("pending")
        self.assertEqual(self.cli("--send")["send"], "DENIED")
        self.assertEqual(self.cli("--reconcile")["state"], "UNKNOWN")

    def test_incomplete(self):
        self.init("incomplete")
        self.assertEqual(self.cli("--send")["send"], "DENIED")
        self.assertEqual(self.cli("--reconcile")["lookup"], "UNKNOWN")

    def test_revoked_real_gate(self):
        self.init()
        self.cli("--revoke")
        self.assertFalse(lab.gate(True, False, True))
        with patch.object(lab, "gate", wraps=lab.gate) as gate:
            self.assertEqual(relay.send(self.root)["send"], "DENIED")
            gate.assert_called_once_with(True, False, True)
        self.assertEqual(self.cli("--send")["send"], "REFUSED")
        self.assertEqual(self.cli("--status")["processor"]["settled"], 5000)

    def test_invalid_requests_and_success(self):
        self.init()
        for index, value in enumerate(["other", 2, 2999, "bank", "prior"]):
            grant = list(relay.GRANT)
            grant[index] = value
            self.assertEqual(relay.process(self.root, *grant), "DENIED")
        self.assertEqual(self.cli("--send")["send"], "COMMITTED")
        self.assertEqual(self.cli("--send")["send"], "REFUSED")
        s = self.cli("--status")
        self.assertEqual(s["state"], "CLOSED")
        self.assertEqual(s["processor"]["effects"], 1)


if __name__ == "__main__":
    unittest.main()
