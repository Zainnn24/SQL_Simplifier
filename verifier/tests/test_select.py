import json
from pathlib import Path
import unittest

import z3

from verifier import InputError, encode_query
from verifier.encoding import _encode_schema, _encode_select


class SelectEncodingTests(unittest.TestCase):
    def test_e2_public_encoder(self):
        fixture = Path(__file__).resolve().parents[1] / "E2-01.json"
        case = json.loads(fixture.read_text(encoding="utf-8"))
        for query, nodes in [("original_sql", 7), ("reference_sql", 3)]:
            with self.subTest(query=query):
                encoded = encode_query(case["schema_sql"], case[query])
                self.assertEqual(encoded["predicate_nodes"], nodes)
                selected = []
                for row in case["sample_rows"]:
                    bindings = [
                        (symbol, z3.IntVal(row[name]))
                        for name, symbol in encoded["columns"].items()
                    ]
                    truth = z3.simplify(z3.substitute(encoded["predicate"], *bindings))
                    self.assertTrue(z3.is_true(truth) or z3.is_false(truth))
                    if z3.is_true(truth):
                        selected.append([row["row_id"]])
                self.assertEqual(selected, case["expected_rows"])

    def test_output_columns_preserve_names_order_and_repeats(self):
        schema = _encode_schema('CREATE TABLE Jobs ("Row_ID" BIGINT NOT NULL, day BIGINT NOT NULL)')
        query = _encode_select(schema, 'SELECT day, JOBS.row_id, ("ROW_ID") FROM jobs WHERE TRUE')
        self.assertEqual(query.projection, ("day", "Row_ID", "Row_ID"))
        self.assertTrue(z3.is_true(query.predicate))
        self.assertEqual(query.predicate_nodes, 1)

    def test_encoding_keeps_schema_constraint_separate_from_where(self):
        encoded = encode_query(
            "CREATE TABLE t(x BIGINT NOT NULL CHECK(FALSE))",
            "SELECT x FROM t WHERE TRUE",
        )
        self.assertTrue(z3.is_false(z3.simplify(encoded["schema_constraint"])))
        self.assertTrue(z3.is_true(encoded["predicate"]))

    def test_rejects_unsupported_query_shapes(self):
        schema = _encode_schema("CREATE TABLE t(x BIGINT NOT NULL)")
        for query in [
            "SELECT x FROM t",
            "SELECT x WHERE TRUE",
            "SELECT x FROM other WHERE TRUE",
            "SELECT x FROM t WHERE TRUE; SELECT x FROM t WHERE FALSE",
            "SELECT DISTINCT x FROM t WHERE TRUE",
            "SELECT x FROM t WHERE TRUE LIMIT 0",
            "SELECT x FROM t WHERE TRUE ORDER BY x",
            "SELECT x FROM t, other WHERE TRUE",
            "SELECT x FROM t JOIN other ON t.x = other.x WHERE TRUE",
            "SELECT x FROM (SELECT x FROM t) AS u WHERE TRUE",
            "SELECT x FROM t WHERE x IN (SELECT x FROM t)",
            "SELECT x FROM t WHERE TRUE UNION ALL SELECT x FROM t WHERE FALSE",
            "SELECT x FROM t AS u WHERE TRUE",
            "SELECT x FROM main.t WHERE TRUE",
            "SELECT x FROM range(3) WHERE TRUE",
            "SELECT * FROM t WHERE TRUE",
            "SELECT t.* FROM t WHERE TRUE",
            "SELECT x AS y FROM t WHERE TRUE",
            "SELECT 1 FROM t WHERE TRUE",
            "SELECT x + 1 FROM t WHERE TRUE",
            "SELECT COUNT(x) FROM t WHERE TRUE",
            "SELECT x FROM t WHERE x IS NULL",
        ]:
            with self.subTest(query=query), self.assertRaises(InputError):
                _encode_select(schema, query)

    def test_unresolved_columns_give_the_same_diagnostic_in_select_and_where(self):
        schema = _encode_schema("CREATE TABLE t(x BIGINT NOT NULL)")
        for column, diagnostic in [
            ("missing", "Unknown column missing"),
            ("other.x", "does not belong to table t"),
        ]:
            for query in [f"SELECT {column} FROM t WHERE TRUE", f"SELECT x FROM t WHERE {column} > 0"]:
                with self.subTest(query=query), self.assertRaisesRegex(InputError, diagnostic):
                    _encode_select(schema, query)
