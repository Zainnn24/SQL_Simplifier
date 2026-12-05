import json
from pathlib import Path
import unittest

import sqlglot
import z3

from verifier import InputError
from verifier.encoding import _encode_predicate, _encode_schema


def check_row(schema, **values):
    """Ask Z3 whether the encoded schema admits this assignment."""
    if set(values) != set(schema.columns):
        raise ValueError("Test rows must bind every declared column.")
    solver = z3.Solver()
    solver.add(schema.schema_constraint)
    for name, value in values.items():
        solver.add(schema.columns[name] == value)
    return solver.check()


class SchemaEncodingTests(unittest.TestCase):
    def test_jobs_ordering_and_unreferenced_column_bounds(self):
        fixture = Path(__file__).resolve().parents[1] / "E2-01.json"
        schema = _encode_schema(json.loads(fixture.read_text(encoding="utf-8"))["schema_sql"])
        self.assertEqual(schema.table, "jobs")
        self.assertEqual(list(schema.columns), ["row_id", "start_day", "end_day"])
        self.assertEqual(check_row(schema, row_id=1, start_day=9, end_day=10), z3.sat)
        self.assertEqual(check_row(schema, row_id=1, start_day=10, end_day=9), z3.unsat)
        for row_id, expected in [
            (-(2**63) - 1, z3.unsat),
            (-(2**63), z3.sat),
            (2**63 - 1, z3.sat),
            (2**63, z3.unsat),
        ]:
            with self.subTest(row_id=row_id):
                self.assertEqual(check_row(schema, row_id=row_id, start_day=10, end_day=10), expected)

    def test_inline_forward_reference_and_named_check(self):
        schema = _encode_schema("""
            CREATE TABLE jobs (
                "Start" BIGINT NOT NULL CHECK (start <= jobs.finish),
                Finish BIGINT NOT NULL,
                CONSTRAINT starts_in_window CHECK (start = -2 OR start > 0 AND NOT (start >= 3))
            ); -- trailing comment
        """)
        for start, finish, expected in [
            (-2, -2, z3.sat), (2, 3, z3.sat), (3, 4, z3.unsat), (2, 1, z3.unsat),
        ]:
            with self.subTest(start=start, finish=finish):
                self.assertEqual(check_row(schema, Start=start, Finish=finish), expected)

    def test_contradictory_checks_still_encode(self):
        schema = _encode_schema("CREATE TABLE t(x BIGINT NOT NULL CHECK(x < 0), CHECK(x >= 0))")
        solver = z3.Solver()
        solver.add(schema.schema_constraint)
        self.assertEqual(solver.check(), z3.unsat)

    def test_bigint_literal_endpoints(self):
        schema = _encode_schema("""
            CREATE TABLE t(x BIGINT NOT NULL,
                CHECK(x = -9223372036854775808 OR x = +9223372036854775807))
        """)
        self.assertEqual(check_row(schema, x=-(2**63)), z3.sat)
        self.assertEqual(check_row(schema, x=2**63 - 1), z3.sat)
        self.assertEqual(check_row(schema, x=0), z3.unsat)

    def test_predicate_counts_the_submitted_tree(self):
        x = z3.Int("x")
        for sql, expected_nodes, truth_at_zero in [
            ("TRUE", 1, True),
            ("FALSE", 1, False),
            ("((x >= -2))", 3, True),
            ("NOT (x != 0)", 4, True),
            ("x >= -2 AND x >= -2", 7, True),
            ("x > 0 OR x < 0", 7, False),
        ]:
            with self.subTest(sql=sql):
                tree = sqlglot.parse_one(sql, read="duckdb")
                condition, nodes = _encode_predicate(tree, "t", {"x": x})
                observed = z3.simplify(z3.substitute(condition, (x, z3.IntVal(0))))
                self.assertEqual(nodes, expected_nodes)
                self.assertTrue(observed.eq(z3.BoolVal(truth_at_zero)))

    def test_rejects_invalid_or_unsupported_schemas(self):
        for sql in [
            "",
            "SELECT 1",
            "CREATE TABLE t(x BIGINT NOT NULL); SELECT 1",
            "CREATE TABLE t(x BIGINT NOT NULL,,)",
            "CREATE TABLE IF NOT EXISTS t(x BIGINT NOT NULL)",
            "CREATE TABLE t AS SELECT 1 AS x",
            "CREATE TABLE t(x BIGINT NOT NULL, X BIGINT NOT NULL)",
            "CREATE TABLE t(x BIGINT)",
            "CREATE TABLE t(x BIGINT NULL)",
            "CREATE TABLE t(x INTEGER NOT NULL)",
            "CREATE TABLE t(x BIGINT NOT NULL DEFAULT 1)",
            "CREATE TABLE t(x BIGINT NOT NULL, CONSTRAINT key_x UNIQUE (x))",
        ]:
            with self.subTest(sql=sql), self.assertRaises(InputError):
                _encode_schema(sql)

    def test_rejects_unsupported_check_terms_and_predicates(self):
        for predicate in [
            "missing = 1", "other.x = 1", "x + 1 = 0", "+x > 0", "CAST(x AS INT) > 0",
            "x IS NULL", "x IN (1, 2)", "x = '2'", "x = 1.5", "x", "x = TRUE",
            "x = 9223372036854775808", "x = -9223372036854775809",
        ]:
            with self.subTest(predicate=predicate), self.assertRaises(InputError):
                _encode_schema(f"CREATE TABLE t(x BIGINT NOT NULL CHECK({predicate}))")
