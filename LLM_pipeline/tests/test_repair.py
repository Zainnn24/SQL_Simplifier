import json
import unittest
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from LLM_pipeline.config import load_run_config
from LLM_pipeline.model import OpenAIModel, ScriptedModel
from LLM_pipeline.prompt import build_prompt
from LLM_pipeline.runner import run_task
from verifier import validate_input, verify


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class RepairTest(unittest.TestCase):
    def setUp(self):
        self.task = json.loads((FIXTURES / "e2-01.jsonl").read_text(encoding="utf-8"))
        self.config = load_run_config(FIXTURES / "e2-scripted-v1.json")

    def run_case(self, model, *, check=verify, preflight=validate_input):
        log = StringIO()
        result = run_task(
            self.task, self.config, repeat=1, model=model, log=log,
            validate_input=preflight, verify=check,
        )
        records = [json.loads(line) for line in log.getvalue().splitlines()]
        self.assertEqual(records[-1]["record_type"], "run_end")
        self.assertEqual(len(records) - 1, result["calls_used"])
        return records[:-1], result

    def test_prompt_strips_comments_without_changing_quoted_tokens(self):
        prompt = build_prompt(
            '-- hidden family\nCREATE TABLE "a--b" (x BIGINT NOT NULL /* outer /* nested */ note */)',
            'SELECT x FROM "a--b" WHERE x/* hidden hint */>=+10 -- hidden reference',
        )
        self.assertIn('CREATE TABLE "a--b" (x BIGINT NOT NULL  )', prompt)
        self.assertIn('SELECT x FROM "a--b" WHERE x >=+10', prompt)
        for hidden in ("hidden family", "nested", "hidden hint", "hidden reference"):
            self.assertNotIn(hidden, prompt)

    def test_scripted_e2_uses_real_verifier_witness_in_retry(self):
        model = ScriptedModel()
        attempts, end = self.run_case(model)
        first, second = attempts
        self.assertEqual(first["check_result"]["status"], "DIFFERENT")
        witness = first["check_result"]["witness"]
        row = witness["row"]
        self.assertLess(row["start_day"], 10)
        self.assertGreaterEqual(row["end_day"], 10)
        self.assertIs(witness["original_truth"], False)
        self.assertIs(witness["candidate_truth"], True)
        self.assertEqual(witness["original_rows"], [])
        self.assertEqual(witness["candidate_rows"], [[row["row_id"]]])
        for column, value in row.items():
            self.assertIn(f"{column}={value}", second["feedback"])
        self.assertEqual(model.prompts[1], model.prompts[0] + "\n\n" + second["feedback"])
        self.assertEqual(second["check_result"]["status"], "EQUIVALENT")
        self.assertEqual((second["check_result"]["original_nodes"],
                          second["check_result"]["candidate_nodes"]), (7, 3))
        self.assertEqual((end["terminal_reason"], end["calls_used"]), ("ACCEPTED", 2))

    def test_invalid_sql_and_changed_projection_are_repaired(self):
        reference = self.task["reference_sql"]
        for bad_sql in ("SELECT FROM", reference.replace("row_id", "start_day")):
            with self.subTest(bad_sql=bad_sql):
                (first, second), end = self.run_case(ScriptedModel((bad_sql, reference)))
                self.assertEqual(first["check_result"]["status"], "INVALID_CANDIDATE")
                self.assertIn(first["check_result"]["diagnostic"], second["feedback"])
                self.assertEqual(end["terminal_reason"], "ACCEPTED")

    def test_extraction_error_preserves_response_and_retries(self):
        raw = chr(96) * 3 + "python\nx\n" + chr(96) * 3
        (first, second), end = self.run_case(ScriptedModel((raw, self.task["reference_sql"])))
        self.assertEqual(first["outcome"], "OUTPUT_ERROR")
        self.assertEqual(first["raw_response"], raw)
        self.assertIsNone(first["candidate_sql"])
        self.assertIsNone(first["check_result"])
        self.assertEqual(first["diagnostic"], second["feedback"])
        self.assertEqual(end["terminal_reason"], "ACCEPTED")

    def test_four_copies_exhaust_call_budget_and_return_original(self):
        original = self.task["original_sql"]
        model = ScriptedModel((original,) * 5)
        attempts, end = self.run_case(model)
        self.assertEqual([attempt["attempt_no"] for attempt in attempts], [1, 2, 3, 4])
        self.assertEqual(len(model.prompts), 4)
        self.assertEqual(end["terminal_reason"], "BUDGET_EXHAUSTED")
        self.assertEqual(end["selected_sql"], original)

    def test_inconclusive_and_replay_error_stop_immediately(self):
        for status in ("INCONCLUSIVE", "REPLAY_ERROR"):
            with self.subTest(status=status):
                verdict = dict(
                    status=status, original_nodes=7, candidate_nodes=3,
                    diagnostic="Test verdict", witness=None,
                )
                check = Mock(return_value=verdict)
                model = ScriptedModel((self.task["reference_sql"],) * 2)
                (first,), end = self.run_case(model, check=check)
                self.assertEqual(first["check_result"], verdict)
                self.assertEqual(end["terminal_reason"], status)
                self.assertIsNone(end["selected_sql"])
                self.assertEqual(len(model.prompts), 1)

    def test_non_ready_preflight_skips_generation_and_verification(self):
        model = Mock()
        check = Mock()
        preflight = Mock(return_value=dict(status="UNSAT_SCHEMA", original_nodes=7, diagnostic=None))
        attempts, end = self.run_case(model, check=check, preflight=preflight)
        self.assertEqual(attempts, [])
        self.assertEqual(end["terminal_reason"], "UNSAT_SCHEMA")
        model.generate.assert_not_called()
        check.assert_not_called()
        preflight.assert_called_once_with(
            self.task["schema_sql"], self.task["original_sql"],
            timeout_ms=self.config["solver_timeout_ms"],
        )

    def test_provider_exception_preserves_unknown_usage(self):
        client = Mock()
        client.responses.create.side_effect = ConnectionError("test network failure")
        check = Mock()
        (first,), end = self.run_case(OpenAIModel(client, "model", {}), check=check)
        self.assertEqual(first["outcome"], "API_ERROR")
        self.assertIsNone(first["input_tokens"])
        self.assertIsNone(first["check_result"])
        self.assertEqual(end["terminal_reason"], "API_ERROR")
        self.assertFalse(end["token_accounting_complete"])
        client.responses.create.assert_called_once()
        check.assert_not_called()

    def test_failed_provider_response_preserves_reported_usage(self):
        client = Mock()
        client.responses.create.return_value = SimpleNamespace(
            status="failed", error=SimpleNamespace(message="test provider failure"),
            output_text="", model="model",
            usage=SimpleNamespace(input_tokens=23, output_tokens=4),
        )
        check = Mock()
        (first,), end = self.run_case(OpenAIModel(client, "model", {}), check=check)
        self.assertEqual(first["outcome"], "API_ERROR")
        self.assertEqual(first["diagnostic"], "test provider failure")
        self.assertEqual(end["terminal_reason"], "API_ERROR")
        for record in (first, end):
            self.assertEqual((record["input_tokens"], record["output_tokens"]), (23, 4))
        self.assertTrue(end["token_accounting_complete"])
        client.responses.create.assert_called_once()
        check.assert_not_called()
