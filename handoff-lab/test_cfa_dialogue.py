import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import cfa_dialogue as cfa

ROOT = Path(__file__).resolve().parent
MARKER = "__CFA_DATA__"
SCRIPT = re.compile(r"""<script\b[^>]*\btype\s*=\s*["']application/json["'][^>]*>(.*?)</script\s*>""", re.I | re.S)


def render():
    template = (ROOT / "console.template.html").read_text(encoding="utf-8")
    if template.count(MARKER) != 1 or sum(s.strip() == MARKER for s in SCRIPT.findall(template)) != 1:
        raise ValueError("Expected exactly one JSON script placeholder")
    data = json.dumps(cfa.export(), ensure_ascii=True, separators=(",", ":"))
    for char in "<>&":
        data = data.replace(char, f"\\u{ord(char):04x}")
    return template.replace(MARKER, data)


def req(key="verified", rid="r1", intent="CHALLENGE"):
    return {"case_id": key, "request_id": rid, "intent": intent}


class DialogueTests(unittest.TestCase):
    def test_jsonl(self):
        ask = json.dumps(req(intent="ASK")).encode()
        challenge = json.dumps(req()).encode()
        lines = [
            b'{"case_id":"verified","case_id":"verified","request_id":"r1","intent":"ASK"}',
            json.dumps(dict(req(), extra=True)).encode(),
            json.dumps(dict(req(), evidence={"endpoint": "resolved"})).encode(),
            json.dumps(req(intent="PUBLISH")).encode(),
            b" " * 9000 + ask, ask, ask, challenge,
            json.dumps(req(rid="r2")).encode(),
        ]
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "cfa_dialogue.py"), "--jsonl"],
            input=b"\n".join(lines) + b"\n", capture_output=True, check=True, timeout=15,
        )
        rows = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual(len(rows), len(lines))
        for row, reason in zip(rows[:5], ["invalid_request"] * 3 + ["unsupported_intent", "invalid_request"]):
            self.assertEqual(row, cfa.reject(reason))
        first, replay, reused, fresh = rows[5:]
        self.assertEqual(first["status"], "question")
        self.assertFalse(first["replay"])
        self.assertEqual(replay, dict(first, replay=True, charged=0))
        self.assertEqual(reused, cfa.reject("request_id_reused"))
        self.assertEqual(fresh["intent"], "CHALLENGE")
        self.assertIn("does_not_imply", fresh)
        self.assertNotIn("question_packet", fresh)

    def test_revision_revocation_and_independence(self):
        dialogue, other = cfa.Dialogue(), cfa.Dialogue()
        before = dialogue.turn(req())
        independent = other.turn(req())
        self.assertEqual(before, independent)
        silent = cfa.builtin_cases()["silent"]
        dialogue.publish("verified", cfa.Case(2, silent.budget, silent.probes))
        after = dialogue.turn(req())
        self.assertEqual((before["findings"]["endpoint"], after["findings"]["endpoint"]), ("resolved", "unknown"))
        self.assertEqual((after["revision"], after["retracts_revision"], after["replay"]), (2, 1, False))
        self.assertEqual(after["charged"], after["spent"])
        self.assertEqual(after["current_revision_spent"], after["revision_spent"])
        self.assertTrue(dialogue.turn(req())["replay"])
        dialogue.revoke("verified")
        for rid in ("r1", "new"):
            self.assertEqual(dialogue.turn(req(rid=rid))["status"], "rejected")
        self.assertEqual(other.turn(req()), dict(independent, replay=True, charged=0))
        self.assertEqual(dialogue.turn(req("silent", "s1"))["findings"]["endpoint"], "unknown")

    def test_question_packet(self):
        dialogue = cfa.Dialogue()
        request = req("silent", intent="ASK")
        answer = dialogue.turn(request)
        packet = answer["question_packet"]
        self.assertEqual((answer["status"], answer["result"], answer["supported"]), ("question", "question_prepared", []))
        self.assertFalse(answer["action_allowed"])
        self.assertFalse(packet["issued"])
        self.assertEqual((packet["case_id"], packet["revision"], packet["scope"]), ("silent", answer["revision"], "endpoint"))
        self.assertEqual(packet["allowed_answer"]["values"], ["resolved", "active", "unknown", "conflict"])
        self.assertEqual(packet["question"], answer["next_question"])
        self.assertEqual(packet["falsifier"], answer["disconfirmation"])
        saved = json.loads(json.dumps(packet))
        packet["allowed_answer"]["values"].clear()
        packet["refs"].append("forged")
        packet["missing"].clear()
        packet["issued"] = True
        self.assertEqual(dialogue.turn(request)["question_packet"], saved)
        self.assertEqual(dialogue.turn(dict(request, answer="resolved")), cfa.reject("invalid_request"))
        self.assertEqual(dialogue.turn(req("silent", "r2"))["findings"]["endpoint"], "unknown")

    def test_sequences(self):
        data = cfa.export()
        rows = data["cases"]
        self.assertEqual(len(rows), 9)
        self.assertEqual({r["id"] for r in rows}, set(cfa.builtin_cases()))
        adverse = set()
        for row in rows:
            with self.subTest(case=row["id"]):
                check, challenge, ask = row["turns"]
                self.assertEqual([t["intent"] for t in row["turns"]], ["CHECK", "CHALLENGE", "ASK"])
                self.assertEqual({p["scope"] for p in check["probes"]}, {"network"})
                self.assertEqual(check["findings"]["endpoint"], "not_checked")
                self.assertEqual(ask["investigation_result"], challenge["result"])
                self.assertEqual(ask["findings"], challenge["findings"])
                self.assertTrue(all(t["action_allowed"] is False for t in row["turns"]))
                packet = ask["question_packet"]
                for scope, value in (("network", "access"), ("endpoint", "active")):
                    if challenge["findings"][scope] == value:
                        adverse.add(value)
                        self.assertEqual(packet["scope"], scope)
                        self.assertIn("Later silence cannot", packet["falsifier"])
                if row["id"] == "fallback":
                    self.assertEqual(challenge["findings"]["network"], "blocked")
                    self.assertGreater(len(challenge["probes"]), 1)
        self.assertEqual(adverse, {"access", "active"})

    def test_correction(self):
        turns = cfa.export()["correction"]["turns"]
        self.assertEqual([t["intent"] for t in turns], ["CHECK", "CHALLENGE", "ASK"] * 2)
        self.assertEqual([t["findings"]["endpoint"] for t in turns], ["not_checked", "resolved", "resolved", "not_checked", "unknown", "unknown"])
        self.assertEqual([t["retracts_revision"] for t in turns], [None] * 3 + [1] * 3)
        self.assertEqual([t["revision"] for t in turns], [1] * 3 + [2] * 3)

    def test_render(self):
        for data in (cfa.export(), {"unsafe": "</script><script>&\u2028é"}):
            with patch.object(cfa, "export", return_value=data):
                html = render()
            self.assertNotIn(MARKER, html)
            payload, = SCRIPT.findall(html)
            self.assertEqual(json.loads(payload), data)
            self.assertTrue(payload.isascii())
            self.assertNotRegex(payload, r"[<>&]")
        for template in ("", MARKER * 2, MARKER):
            with patch.object(Path, "read_text", return_value=template):
                self.assertRaises(ValueError, render)


if __name__ == "__main__":
    if sys.argv[1:] == ["--render"]:
        html = render()
        with (ROOT / "CFA-Agent.html").open("x", encoding="utf-8") as output:
            output.write(html)
    else:
        unittest.main()