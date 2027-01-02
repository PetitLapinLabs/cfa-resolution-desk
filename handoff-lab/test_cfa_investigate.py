import asyncio
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from cfa_investigate import Case, Investigator, Probe, builtin_cases, create_server

HERE = Path(__file__).resolve().parent
SCRIPT = "cfa_investigate.py"
FULL, NET = "REVIEW_INCIDENT", "VERIFY_CONTAINMENT"
FIELDS = set("case_id request_id revision goal findings result status spent "
             "revision_spent probes missing next_check action_allowed".split())
REJECT = {"status", "result", "action_allowed"}
EXPECTED = {
    "silent": ("incomplete", "inconclusive"),
    "verified": ("complete", "condition_resolved"),
    "active": ("complete", "condition_active"),
    "breach": ("complete", "access_observed"),
    "conflict": ("incomplete", "conflict"),
    "limited": ("incomplete", "inconclusive"),
    "recovered": ("complete", "condition_resolved"),
    "mirrors": ("incomplete", "conflict"),
    "offline": ("incomplete", "inconclusive"),
}


def args(case="verified", rid="r", goal=FULL):
    return dict(case_id=case, request_id=rid, goal=goal)


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        self.calls = Counter()
        self.net = self.probe("net", "blocked", scope="network")
        self.host = self.probe("host", "resolved")
        self.receipt = self.probe("receipt", "accepted", scope="receipt")

    def probe(self, name, value, scope="endpoint", root=None, fallback=False, **changes):
        def read():
            self.calls[name] += 1
            if isinstance(value, Exception):
                raise value
            return dict(dict(scope=scope, value=value, ref=name, fresh=True,
                             complete=True), **changes)
        return Probe(name, scope, root or name, read, fallback)

    def check_answer(self, answer, expected):
        self.assertEqual(set(answer), REJECT if expected[0] == "rejected" else FIELDS)
        self.assertEqual((answer["status"], answer["result"]), expected)
        self.assertIs(answer["action_allowed"], False)
        if expected[0] != "rejected":
            self.assertEqual(set(answer["findings"]), {"receipt", "network", "endpoint"})
            for item in answer["probes"]:
                fields = {"probe", "root", "scope", "state", "reused"}
                if item["state"] not in ("unverified", "reader_error"):
                    fields.add("ref")
                self.assertEqual(set(item), fields)

    def test_jsonl(self):
        self.assertEqual(set(builtin_cases()), set(EXPECTED))
        encode = lambda obj: json.dumps(obj).encode("utf-8")
        valid = encode(args())
        lines = [b'{"case_id":"verified",' + valid[1:],
                 encode(dict(args(), authorized=True)), valid + b" " * 9000,
                 encode(args("absent"))]
        lines.extend(encode(args(key, key)) for key in EXPECTED)
        proc = subprocess.run([sys.executable, "-B", SCRIPT, "--jsonl"], cwd=HERE,
                              input=b"\n".join(lines) + b"\n", capture_output=True,
                              timeout=15, check=True)
        answers = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual(len(answers), len(lines))
        for answer, reason in zip(answers[:4], ["invalid_request"] * 3 + ["unavailable"]):
            self.check_answer(answer, ("rejected", reason))
        for key, answer in zip(EXPECTED, answers[4:]):
            with self.subTest(case=key):
                self.check_answer(answer, EXPECTED[key])
                self.assertEqual({k: answer[k] for k in args()}, args(key, key))

    def test_scope_reuse_and_replay(self):
        agent = Investigator({"a": Case(1, 3, (self.receipt, self.host, self.net))})
        ask = agent.investigate
        first = ask("a", "n", NET)
        self.assertEqual(self.calls, {"net": 1})
        self.assertEqual((first["result"], first["spent"]), ("contained", 1))
        saved = json.loads(json.dumps(first))
        first["probes"][0]["state"] = "access"
        first["findings"].clear()
        self.assertEqual(ask("a", "n", NET), saved)
        full = ask("a", "f", FULL)
        self.check_answer(full, EXPECTED["verified"])
        self.assertEqual((full["spent"], full["revision_spent"]), (2, 3))
        self.assertEqual(ask("a", "f", FULL), full)
        again = ask("a", "g", FULL)
        self.assertEqual((again["spent"], again["revision_spent"]), (0, 3))
        self.assertTrue(all(p["reused"] for p in again["probes"]))
        self.assertEqual(self.calls, {"net": 1, "host": 1, "receipt": 1})

    def test_mirror_disagreement(self):
        mirror = self.probe("mirror", "active", root="host")
        for pair in ((self.host, mirror), (mirror, self.host)):
            self.calls.clear()
            agent = Investigator({"a": Case(1, 3, (self.net, *pair))})
            self.check_answer(agent.investigate("a", "r", FULL), EXPECTED["conflict"])
            self.assertEqual(self.calls, {"net": 1, "host": 1, "mirror": 1})

    def test_unverified_and_fallback(self):
        for change in ({"fresh": False}, {"complete": False}, {"value": "unknown"},
                       {"ref": "bad ref"}, {"fresh": 1}, {"value": ["resolved"]}):
            with self.subTest(change=change):
                bad = self.probe("bad", **({"value": "resolved"} | change))
                agent = Investigator({"a": Case(1, 2, (self.net, bad))})
                self.check_answer(agent.investigate("a", "r", FULL), EXPECTED["silent"])
        lost = self.probe("lost", "resolved", complete=False)
        for root, expected in (("lost", "silent"), ("other", "recovered")):
            self.calls.clear()
            backup = self.probe("backup", "resolved", root=root, fallback=True)
            agent = Investigator({"a": Case(1, 3, (self.net, lost, backup))})
            self.check_answer(agent.investigate("a", "r", FULL), EXPECTED[expected])
            self.assertEqual(self.calls["backup"], int(root == "other"))

    def test_error_and_zero_budget(self):
        broken = self.probe("broken", RuntimeError("private-marker"), scope="network")
        for budget in (0, 2):
            agent = Investigator({"a": Case(1, budget, (broken, self.host))})
            for rid in ("r", "s"):
                answer = agent.investigate("a", rid, FULL)
                self.check_answer(answer, EXPECTED["offline"])
                self.assertNotIn("private-marker", json.dumps(answer))
                if budget:
                    self.assertEqual(answer["probes"][0]["state"], "reader_error")
            self.assertEqual(self.calls, {"broken": 1} if budget else {})

    def test_revoke_publish_and_bindings(self):
        case = Case(1, 2, (self.net, self.host))
        agent = Investigator({"a": case, "b": case})
        ask = agent.investigate
        self.check_answer(ask("a", "r", FULL), EXPECTED["verified"])
        other = ask("b", "s", FULL)
        agent.revoke("a")
        self.check_answer(ask("a", "r", FULL), ("rejected", "unavailable"))
        self.check_answer(ask("b", "r", FULL), ("rejected", "request_id_reused"))
        agent.publish("a", Case(2, 2, (self.net, self.probe("host", "active"))))
        with self.assertRaises(ValueError):
            agent.publish("a", case)
        self.check_answer(ask("a", "r", NET), ("rejected", "request_id_reused"))
        revised = ask("a", "r", FULL)
        self.check_answer(revised, EXPECTED["active"])
        self.assertEqual(revised["revision"], 2)
        self.assertEqual(ask("b", "s", FULL), other)
        self.assertEqual(self.calls, {"net": 3, "host": 3})

    def test_concurrent_replay(self):
        agent = Investigator({"a": Case(1, 2, (self.net, self.host))})
        gate = Barrier(8, timeout=10)

        def run(_):
            gate.wait()
            return agent.investigate("a", "r", FULL)

        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(run, range(8)))
        self.check_answer(answers[0], EXPECTED["verified"])
        self.assertEqual(answers, [answers[0]] * 8)
        self.assertEqual(self.calls, {"net": 1, "host": 1})

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP SDK absent")
    def test_mcp(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        def unpack(result):
            return getattr(result, "structuredContent", None) or json.loads(result.content[0].text)

        async def exercise():
            server = create_server(Investigator(builtin_cases()))
            self.assertEqual({t.name for t in await server.list_tools()}, {"cfa_investigate"})
            env = {}
            if os.name == "nt" and os.environ.get("PYTHONPATH"):
                env["PYTHONPATH"] = os.environ["PYTHONPATH"]
            params = StdioServerParameters(command=sys.executable, args=["-B", SCRIPT, "--stdio"],
                                           cwd=str(HERE), env=env)
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue({"cfa_check", "cfa_investigate"} <= tools.keys())
                schema = tools["cfa_investigate"].inputSchema
                self.assertEqual(set(schema["properties"]), set(args()))
                self.assertEqual(set(schema["required"]), set(args()))
                previous = None
                for key in ("silent", "verified", "verified"):
                    result = await client.call_tool("cfa_investigate", args(key, key))
                    self.assertFalse(result.isError)
                    answer = unpack(result)
                    self.check_answer(answer, EXPECTED[key])
                    if previous and previous["case_id"] == key:
                        self.assertEqual(answer, previous)
                    previous = answer
                invalid = await client.call_tool("cfa_investigate", dict(args(), authorized=True))
                if not invalid.isError:
                    answer = unpack(invalid)
                    self.assertEqual(answer["status"], "rejected")
                    self.assertIs(answer["action_allowed"], False)
                legacy = await client.call_tool("cfa_check", {
                    k: "absent" for k in tools["cfa_check"].inputSchema.get("required", [])})
                self.assertFalse(legacy.isError)
                legacy_result = unpack(legacy)
                self.assertEqual(legacy_result["status"], "UNKNOWN_CASE")
                self.assertIs(legacy_result["action_ready"], False)

                legacy_clear = await client.call_tool("cfa_check", {"case_id": "clear"})
                self.assertFalse(legacy_clear.isError)
                self.assertEqual(unpack(legacy_clear)["status"], "READY_FOR_HOST_RECHECK")

        asyncio.run(asyncio.wait_for(exercise(), timeout=45))


if __name__ == "__main__":
    unittest.main()