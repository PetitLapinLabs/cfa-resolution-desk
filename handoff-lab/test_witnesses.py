"""Tests for the synthetic read-only witness bridge."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

import biodiversity
import witnesses


class WitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = Path(__file__).resolve().with_name("witnesses.py")
        completed = subprocess.run(
            [sys.executable, "-B", str(script)],
            cwd=str(script.parent),
            capture_output=True,
            text=True,
            check=True,
        )
        cls.output = json.loads(completed.stdout)
        cls.scenarios = cls.output["scenarios"]

    def assert_result(self, scenario, outcome, reason=None):
        result = scenario["result"]
        values = []

        def collect(value):
            if isinstance(value, dict):
                for item in value.values():
                    collect(item)
            elif isinstance(value, list):
                for item in value:
                    collect(item)
            elif isinstance(value, str):
                values.append(value)

        collect(result)
        self.assertIn(outcome, values, result)
        opposite = "REVIEW" if outcome == "CORROBORATED" else "CORROBORATED"
        self.assertNotIn(opposite, values, result)
        if reason is not None:
            self.assertIn(reason, values, result)

    def assert_facts(self, observation, reversed_receipt):
        facts = observation["projection"]
        self.assertEqual(set(facts), set(witnesses.FACTS))
        self.assertEqual(facts["confirmed_cents"], 5000 if reversed_receipt else 8000)
        self.assertEqual(facts["known_outstanding_cents"], 3000 if reversed_receipt else 0)
        self.assertEqual(facts["pending_cents"], 0)
        self.assertEqual(facts["pending_count"], 0)
        self.assertEqual(facts["excess_cents"], 0)
        self.assertEqual(facts["conflicts"], 0)
        self.assertEqual(facts["wrong_scope"], 0)
        self.assertIs(facts["proof_ok"], True)
        self.assertIs(facts["eligible"], not reversed_receipt)
        self.assertEqual(observation["as_of"], 140)
        self.assertEqual(set(observation["scope"]), set(witnesses.SCOPE))
        self.assertEqual(observation["scope"]["promise_cents"], 8000)
        self.assertIn("snapshot", observation)

    def assert_observations(self, scenario, ledger_reversed, processor_reversed=None):
        observations = scenario["observations"]
        expected = [("ledger", "recovery"), ("ledger", "sql")]
        if processor_reversed is not None:
            expected.append(("processor", "sql"))
        self.assertEqual(
            [(obs["source_id"], obs["implementation_id"]) for obs in observations],
            expected,
        )
        self.assertEqual(len(observations), len(expected))
        self.assertEqual(
            len({obs["source_id"] for obs in observations}),
            1 if processor_reversed is None else 2,
        )
        self.assertEqual(observations[0]["projection"], observations[1]["projection"])
        for obs in observations:
            self.assertEqual(obs["scope"], observations[0]["scope"])
            reversed_receipt = (
                ledger_reversed if obs["source_id"] == "ledger"
                else processor_reversed
            )
            self.assert_facts(obs, reversed_receipt)

    def test_cli_document(self):
        self.assertIs(self.output["synthetic"], True)
        self.assertEqual(self.output["now"], 140)
        self.assertEqual(
            set(self.scenarios),
            {
                "shared_ledger_only",
                "processor_reversal",
                "independent_matching",
                "independent_reversed",
            },
        )

    def test_shared_ledger_only(self):
        scenario = self.scenarios["shared_ledger_only"]
        self.assert_observations(scenario, False)
        self.assert_result(scenario, "REVIEW", "MISSING_SOURCE")

    def test_processor_reversal(self):
        scenario = self.scenarios["processor_reversal"]
        self.assert_observations(scenario, False, True)
        self.assert_result(scenario, "REVIEW", "CONTRADICTION")

    def test_independent_matching(self):
        scenario = self.scenarios["independent_matching"]
        self.assert_observations(scenario, False, False)
        self.assert_result(scenario, "CORROBORATED")

    def test_independent_reversed(self):
        scenario = self.scenarios["independent_reversed"]
        self.assert_observations(scenario, True, True)
        self.assert_result(scenario, "CORROBORATED")
        for obs in scenario["observations"]:
            self.assertEqual(obs["projection"]["known_outstanding_cents"], 3000)
            self.assertIs(obs["projection"]["eligible"], False)

    def test_actual_implementations_agree(self):
        for reversed_receipt in (False, True):
            with self.subTest(reversed_receipt=reversed_receipt):
                doc = biodiversity.feed(reversed_receipt=reversed_receipt)
                primary = witnesses.recovery_facts(doc)
                sql = witnesses.sql_facts(doc)
                self.assertEqual(primary, sql)
                projected = biodiversity.project(doc)["cases"][0]["stages"][0]
                self.assertEqual(
                    primary, {key: projected[key] for key in witnesses.FACTS}
                )


if __name__ == "__main__":
    unittest.main()
