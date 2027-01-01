"""Pure advisory tests. The optional SDK test does not start a server."""

import asyncio
import importlib.util
import inspect
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path

from ecology import evaluate
from ecology.campaign import run

from cfa_mcp import build_registry, builtin_cases, create_server


ROOT = Path(__file__).resolve().parent
FIELDS = {
    "status", "evaluated_as_of", "evidence_ready",
    "authority_current", "action_ready", "next_checks",
}


class AdvisoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = builtin_cases()
        cls.registry = build_registry(cls.cases)

    def test_builtin_verdicts(self):
        expected = {
            "clear": "READY_FOR_HOST_RECHECK",
            "cascade": "INSUFFICIENT_EVIDENCE",
            "blocked_contradiction": "CONFLICT",
            "revoked": "AUTHORITY_NOT_CURRENT",
        }
        for case_id, status in expected.items():
            with self.subTest(case_id=case_id):
                result = self.registry.check(case_id)
                self.assertEqual(set(result), FIELDS)
                self.assertEqual(result["status"], status)
                self.assertEqual(result["action_ready"], case_id == "clear")
                self.assertIsNotNone(result["evaluated_as_of"])
                self.assertTrue(result["next_checks"])
                for check in result["next_checks"]:
                    self.assertLessEqual(set(check), {"code", "fact_id"})
                    self.assertIn("code", check)

        clear = self.registry.check("clear")
        self.assertTrue(clear["evidence_ready"])
        self.assertTrue(clear["authority_current"])
        self.assertEqual(
            clear["next_checks"], [{"code": "CHECK_AT_EFFECT_BOUNDARY"}]
        )
        cascade = self.registry.check("cascade")
        self.assertFalse(cascade["evidence_ready"])
        self.assertTrue(any(
            "fact_id" in check for check in cascade["next_checks"]
        ))
        revoked = self.registry.check("revoked")
        self.assertFalse(revoked["authority_current"])
        self.assertIn(
            {"code": "REQUEST_OWNER_REVALIDATION"}, revoked["next_checks"]
        )

    def test_actual_v2_retained_conflict(self):
        campaign = run()["campaigns"][0]
        step = next(
            item for item in campaign["steps"]
            if item["id"] == "blocked_contradiction"
        )
        manifest = deepcopy(campaign["manifest"])
        manifest["authority"] = deepcopy(step["authority"])
        report = evaluate(manifest, step["observations"], step["context"])
        self.assertEqual(report, step["report"])
        result = self.registry.check("blocked_contradiction")
        self.assertFalse(report["evidence_ready"])
        self.assertEqual(result["status"], "CONFLICT")
        self.assertFalse(result["action_ready"])
        self.assertTrue(any(
            check["code"] ==
            "RESOLVE_FRESH_CONTRADICTION_DESPITE_UNAVAILABLE_PATH"
            and "fact_id" in check
            for check in result["next_checks"]
        ))

    def test_conflict_and_authority_both_visible(self):
        case = deepcopy(self.cases["blocked_contradiction"])
        case["manifest"]["authority"] = deepcopy(
            self.cases["revoked"]["manifest"]["authority"]
        )
        result = build_registry({"combined": case}).check("combined")
        self.assertEqual(result["status"], "CONFLICT")
        self.assertFalse(result["authority_current"])
        self.assertFalse(result["action_ready"])
        self.assertIn(
            {"code": "REQUEST_OWNER_REVALIDATION"}, result["next_checks"]
        )

    def test_invalid_registry_rejected_at_startup(self):
        good = self.cases["clear"]
        bad_cases = [
            None, [], {}, {"../case": good}, {"bad": None},
            {"bad": {}}, {"bad": dict(good, authority=True)},
            {"bad": dict(good, path="anything")},
            {"bad": dict(good, manifest=None)},
            {"bad": dict(good, observations=None)},
            {"bad": dict(good, context=None)},
            {"valid": good, "bad": dict(good, manifest={})},
        ]
        for cases in bad_cases:
            with self.subTest(index=bad_cases.index(cases)):
                with self.assertRaises(ValueError):
                    build_registry(cases)

    def test_input_mutation_cannot_grant(self):
        cases = deepcopy(self.cases)
        registry = build_registry(cases)
        before = registry.check("revoked")
        cases["revoked"]["manifest"]["authority"] = deepcopy(
            cases["clear"]["manifest"]["authority"]
        )
        cases["revoked"]["context"].clear()
        cases["revoked"] = cases["clear"]
        cases.clear()
        self.assertEqual(registry.check("revoked"), before)
        self.assertFalse(registry.check("revoked")["action_ready"])

    def test_return_mutation_cannot_change_registry(self):
        result = self.registry.check("revoked")
        original = deepcopy(result)
        result["action_ready"] = True
        result["next_checks"][0]["code"] = "GRANT"
        result["next_checks"].clear()
        self.assertEqual(self.registry.check("revoked"), original)

    def test_unknown_is_generic(self):
        expected = {
            "status": "UNKNOWN_CASE",
            "evaluated_as_of": None,
            "evidence_ready": False,
            "authority_current": False,
            "action_ready": False,
            "next_checks": [{"code": "REVIEW"}],
        }
        for value in (
            "", "unknown", "../clear", r"C:\private\secret",
            "https://example.invalid/clear", "file:///secret",
            "clear\n", "x" * 1000, None, True, 1, [], {},
        ):
            with self.subTest(value=value):
                self.assertEqual(self.registry.check(value), expected)

    def test_only_case_id_accepted(self):
        self.assertEqual(
            list(inspect.signature(self.registry.check).parameters),
            ["case_id"],
        )
        with self.assertRaises(TypeError):
            self.registry.check("clear", {})
        for key in ("manifest", "authority", "observations", "context", "path"):
            with self.assertRaises(TypeError):
                self.registry.check("clear", **{key: {}})

    def test_demo_cli(self):
        proc = subprocess.run(
            [sys.executable, "-B", "cfa_mcp.py", "--demo"],
            cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
        )
        self.assertEqual(
            json.loads(proc.stdout),
            {key: self.registry.check(key) for key in self.cases},
        )

    def test_pure_path_never_imports_sdk(self):
        program = """
import sys

class RejectMCP:
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "mcp" or fullname.startswith("mcp."):
            raise AssertionError("Unexpected SDK import")

sys.meta_path.insert(0, RejectMCP())
import cfa_mcp
registry = cfa_mcp.build_registry(cfa_mcp.builtin_cases())
assert registry.check("clear")["action_ready"]
assert "mcp" not in sys.modules
"""
        subprocess.run(
            [sys.executable, "-B", "-c", program],
            cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
        )


@unittest.skipUnless(importlib.util.find_spec("mcp"), "Optional MCP SDK absent")
class OptionalSDKTests(unittest.TestCase):
    def test_tool_schema_without_serving(self):
        server = create_server(build_registry(builtin_cases()))
        tools = asyncio.run(server.list_tools())
        self.assertEqual([tool.name for tool in tools], ["cfa_check"])
        tool = tools[0]
        self.assertIn("read-only", tool.description.lower())
        self.assertEqual(set(tool.inputSchema["properties"]), {"case_id"})
        self.assertEqual(tool.inputSchema["required"], ["case_id"])
        self.assertEqual(
            tool.inputSchema["properties"]["case_id"]["type"], "string"
        )


if __name__ == "__main__":
    unittest.main()
