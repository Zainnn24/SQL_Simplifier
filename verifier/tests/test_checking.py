import json
import unittest
from pathlib import Path
from unittest.mock import patch

import z3

from verifier import validate_input
from verifier.checking import _check_schema
from verifier.encoding import _encode_schema


class CheckSchemaTests(unittest.TestCase):
    def test_schema_with_a_legal_row(self):
        schema = _encode_schema(
            "CREATE TABLE jobs(start_day BIGINT NOT NULL, end_day BIGINT NOT NULL, "
            "CHECK(start_day <= end_day))"
        )
        self.assertEqual(_check_schema(schema, timeout_ms=5000), (z3.sat, None))

    def test_conflicting_checks_admit_no_row(self):
        schema = _encode_schema("CREATE TABLE t(x BIGINT NOT NULL, CHECK(x < 0), CHECK(x >= 0))")
        self.assertEqual(_check_schema(schema, timeout_ms=5000), (z3.unsat, None))

    def test_unknown_preserves_timeout_reason(self):
        schema = _encode_schema("CREATE TABLE t(x BIGINT NOT NULL)")
        # Simulate a timeout so the test is independent of machine speed.
        with patch("verifier.checking.z3.Solver") as make_solver:
            solver = make_solver.return_value
            solver.check.return_value = z3.unknown
            solver.reason_unknown.return_value = "timeout"
            self.assertEqual(_check_schema(schema, timeout_ms=25), (z3.unknown, "timeout"))
            solver.set.assert_called_once_with(timeout=25)

    def test_invalid_timeout_is_rejected(self):
        schema = _encode_schema("CREATE TABLE t(x BIGINT NOT NULL)")
        for timeout in (0, -1, False, True, 1.5, 2**32):
            with self.subTest(timeout=timeout), self.assertRaisesRegex(ValueError, "timeout_ms"):
                _check_schema(schema, timeout_ms=timeout)


class ValidateInputTests(unittest.TestCase):
    def test_e2_preflight(self):
        fixture = Path(__file__).resolve().parents[1] / "E2-01.json"
        task = json.loads(fixture.read_text(encoding="utf-8"))
        result = validate_input(task["schema_sql"], task["original_sql"], timeout_ms=5000)
        self.assertEqual(result, {"status": "READY", "original_nodes": 7, "diagnostic": None})

    def test_always_false_original_is_ready(self):
        result = validate_input(
            "CREATE TABLE t(x BIGINT NOT NULL)", "SELECT x FROM t WHERE FALSE", timeout_ms=5000
        )
        self.assertEqual(result, {"status": "READY", "original_nodes": 1, "diagnostic": None})

    def test_invalid_source_identifies_the_sql_error(self):
        for schema_sql, original_sql, detail in [
            ("CREATE TABLE t(x BIGINT)", "SELECT x FROM t WHERE TRUE", "NOT NULL"),
            (
                "CREATE TABLE t(x BIGINT NOT NULL CHECK(FALSE))",
                "SELECT x FROM t WHERE TRUE LIMIT 1",
                "LIMIT",
            ),
        ]:
            with self.subTest(schema_sql=schema_sql, original_sql=original_sql):
                result = validate_input(schema_sql, original_sql, timeout_ms=5000)
                self.assertEqual(result["status"], "INVALID_INPUT")
                self.assertIsNone(result["original_nodes"])
                self.assertIn(detail, result["diagnostic"].upper())

    def test_unsat_schema_retains_the_original_size(self):
        result = validate_input(
            "CREATE TABLE t(x BIGINT NOT NULL CHECK(x < 0), CHECK(x >= 0))",
            "SELECT x FROM t WHERE x = 0",
            timeout_ms=5000,
        )
        self.assertEqual(result["status"], "UNSAT_SCHEMA")
        self.assertEqual(result["original_nodes"], 3)
        self.assertTrue(result["diagnostic"])

    def test_timeout_is_forwarded_and_reported_as_inconclusive(self):
        with patch("verifier.checking._check_schema", return_value=(z3.unknown, "timeout")) as check:
            result = validate_input(
                "CREATE TABLE t(x BIGINT NOT NULL)", "SELECT x FROM t WHERE x = 0", timeout_ms=37
            )
        self.assertEqual(check.call_args.kwargs["timeout_ms"], 37)
        self.assertEqual(
            result, {"status": "INCONCLUSIVE", "original_nodes": 3, "diagnostic": "timeout"}
        )
