import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

import z3

from verifier import verify
from verifier.encoding import _encode_schema, _encode_select


class E2VerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(__file__).resolve().parents[1]
        case = json.loads((directory / "E2-01.json").read_text(encoding="utf-8"))
        cls.schema = case["schema_sql"]
        cls.original = case["original_sql"]
        cls.reference = case["reference_sql"]

    def test_smaller_reference_and_copy_are_both_equivalent(self):
        for candidate, nodes in [(self.reference, 3), (self.original, 7)]:
            with self.subTest(candidate=candidate):
                result = verify(self.schema, self.original, candidate, timeout_ms=5000)
                self.assertEqual(result, {
                    "status": "EQUIVALENT", "original_nodes": 7, "candidate_nodes": nodes,
                    "diagnostic": None, "witness": None,
                })

    def test_wrong_candidate_returns_a_legal_confirmed_witness(self):
        candidate = "SELECT row_id FROM jobs WHERE end_day >= 10"
        result = verify(self.schema, self.original, candidate, timeout_ms=5000)
        self.assertEqual(result["status"], "DIFFERENT")
        self.assertEqual((result["original_nodes"], result["candidate_nodes"]), (7, 3))
        self.assertIsNone(result["diagnostic"])
        witness = result["witness"]
        row = witness["row"]
        # Any legal distinguishing job is a valid witness, regardless of Z3's row_id choice.
        self.assertEqual(set(row), {"row_id", "start_day", "end_day"})
        self.assertLess(row["start_day"], 10)
        self.assertGreaterEqual(row["end_day"], 10)
        self.assertIs(witness["original_truth"], False)
        self.assertIs(witness["candidate_truth"], True)
        self.assertEqual(witness["original_rows"], [])
        self.assertEqual(witness["candidate_rows"], [[row["row_id"]]])

    def test_removing_the_check_changes_the_verdict(self):
        schema = (
            "CREATE TABLE jobs(row_id BIGINT NOT NULL, "
            "start_day BIGINT NOT NULL, end_day BIGINT NOT NULL)"
        )
        result = verify(schema, self.original, self.reference, timeout_ms=5000)
        self.assertEqual(result["status"], "DIFFERENT")
        row = result["witness"]["row"]
        self.assertGreaterEqual(row["start_day"], 10)
        self.assertLess(row["end_day"], 10)


class VerifyTests(unittest.TestCase):
    schema = "CREATE TABLE t(x BIGINT NOT NULL, y BIGINT NOT NULL)"
    original = "SELECT x, y FROM t WHERE TRUE"

    def test_distinguishes_input_and_candidate_errors(self):
        cases = [
            ("CREATE TABLE t(x BIGINT)", self.original, self.original, "INVALID_INPUT", None, None),
            (self.schema, "SELECT missing FROM t WHERE TRUE", self.original, "INVALID_INPUT", None, None),
            (self.schema, self.original, "SELECT y, x FROM t WHERE TRUE", "INVALID_CANDIDATE", 1, 1),
            (self.schema, self.original, "SELECT x, y FROM t WHERE TRUE LIMIT 1", "INVALID_CANDIDATE", 1, None),
            (self.schema, self.original, "SELECT x, y FROM other WHERE TRUE", "INVALID_CANDIDATE", 1, None),
        ]
        for schema, original, candidate, status, original_size, candidate_size in cases:
            with self.subTest(original=original, candidate=candidate, schema=schema):
                result = verify(schema, original, candidate, timeout_ms=5000)
                self.assertEqual(result["status"], status)
                self.assertEqual(result["original_nodes"], original_size)
                self.assertEqual(result["candidate_nodes"], candidate_size)
                self.assertTrue(result["diagnostic"])
                self.assertIsNone(result["witness"])

    def test_unsatisfiable_schema_takes_precedence_over_candidate(self):
        result = verify(
            "CREATE TABLE t(x BIGINT NOT NULL CHECK(x > 0), CHECK(x < 0))",
            "SELECT x FROM t WHERE TRUE", "SELECT * FROM t", timeout_ms=5000,
        )
        self.assertEqual(result["status"], "UNSAT_SCHEMA")
        self.assertEqual(result["original_nodes"], 1)
        self.assertIsNone(result["candidate_nodes"])
        self.assertIsNone(result["witness"])
        self.assertTrue(result["diagnostic"])

    def test_bigint_upper_bound_makes_comparison_equivalent_to_true(self):
        candidate = "SELECT x, y FROM t WHERE x <= 9223372036854775807"
        result = verify(self.schema, self.original, candidate, timeout_ms=5000)
        self.assertEqual(result["status"], "EQUIVALENT")
        self.assertEqual((result["original_nodes"], result["candidate_nodes"]), (1, 3))

    def test_replay_at_bigint_minimum_with_quoted_and_repeated_columns(self):
        schema = 'CREATE TABLE "Job ""log""" ("Day" BIGINT NOT NULL, "id" BIGINT NOT NULL CHECK(id = 42))'
        select = 'SELECT id, "Day", ID FROM "Job ""log""" WHERE '
        result = verify(schema, select + "TRUE", select + 'day > -9223372036854775808;', timeout_ms=5000)
        self.assertEqual(result["status"], "DIFFERENT")
        self.assertEqual(result["witness"], {
            "row": {"Day": -(2**63), "id": 42},
            "original_truth": True, "candidate_truth": False,
            "original_rows": [[42, -(2**63), 42]], "candidate_rows": [],
        })

    def test_unknown_from_either_check_is_inconclusive(self):
        for outcomes, candidate_size in [([z3.unknown], None), ([z3.sat, z3.unknown], 1)]:
            # Keep timeouts deterministic and verify the per-check time allowance.
            solvers = [Mock() for _ in outcomes]
            for solver, outcome in zip(solvers, outcomes):
                solver.check.return_value = outcome
                solver.reason_unknown.return_value = "timeout"
            with self.subTest(outcomes=outcomes), patch("verifier.checking.z3.Solver", side_effect=solvers):
                result = verify(self.schema, self.original, self.original, timeout_ms=37)
                self.assertEqual(result, {
                    "status": "INCONCLUSIVE", "original_nodes": 1, "candidate_nodes": candidate_size,
                    "diagnostic": "timeout", "witness": None,
                })
                for solver in solvers:
                    solver.set.assert_called_once_with(timeout=37)


class ReplayFailureTests(unittest.TestCase):
    def test_duckdb_rejects_model_row_if_encoder_misses_a_check(self):
        schema = "CREATE TABLE t(x BIGINT NOT NULL CHECK(x < 0))"
        original = "SELECT x FROM t WHERE FALSE"
        candidate = "SELECT x FROM t WHERE x = 7"
        # Inject an encoding defect. Z3 can choose 7, but DuckDB must reject the insert.
        missed_check = _encode_schema("CREATE TABLE t(x BIGINT NOT NULL)")
        with patch("verifier.checking._encode_schema", return_value=missed_check):
            result = verify(schema, original, candidate, timeout_ms=5000)
        self.assertEqual(result["status"], "REPLAY_ERROR")
        self.assertIsNone(result["witness"])
        for detail in ("'x': 7", "CHECK", schema, original, candidate, "5000"):
            self.assertIn(detail, result["diagnostic"])

    def test_replay_checks_truth_direction_and_projected_values(self):
        schema = "CREATE TABLE t(x BIGINT NOT NULL CHECK(x = 1), y BIGINT NOT NULL CHECK(y = 2))"
        original = "SELECT x FROM t WHERE TRUE"
        candidate = "SELECT x FROM t WHERE FALSE"

        def flip_predicate(schema, sql):
            query = _encode_select(schema, sql)
            return replace(query, predicate=z3.Not(query.predicate))

        def swap_output_column(schema, sql):
            query = _encode_select(schema, sql)
            return replace(query, projection=("y",))

        for defect in [flip_predicate, swap_output_column]:
            with self.subTest(defect=defect.__name__), patch(
                "verifier.checking._encode_select", side_effect=defect
            ):
                result = verify(schema, original, candidate, timeout_ms=5000)
                self.assertEqual(result["status"], "REPLAY_ERROR")
                self.assertIsNone(result["witness"])
                self.assertIn("Replay mismatch", result["diagnostic"])
                self.assertIn("DuckDB returned", result["diagnostic"])
