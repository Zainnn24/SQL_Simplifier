"""Confirm a Z3 disagreement on one legal row in an isolated DuckDB database."""

import duckdb
from sqlglot import exp
from sqlglot.errors import SqlglotError
import z3

from .contracts import Witness
from .encoding import _EncodedSelect, _PreparedSchema


class ReplayError(Exception):
    """The solver's predicted disagreement could not be reproduced."""


def replay_counterexample(
    schema_sql: str,
    schema: _PreparedSchema,
    original: _EncodedSelect,
    candidate: _EncodedSelect,
    model: z3.ModelRef,
) -> Witness:
    # Populate every declared column, even if only one of them decides the WHERE.
    row = {
        name: model.eval(symbol, model_completion=True).as_long()
        for name, symbol in schema.columns.items()
    }
    original_value = model.eval(original.predicate, model_completion=True)
    candidate_value = model.eval(candidate.predicate, model_completion=True)
    if z3.is_true(original_value) and z3.is_false(candidate_value):
        expected_truths = (True, False)
    elif z3.is_false(original_value) and z3.is_true(candidate_value):
        expected_truths = (False, True)
    else:
        raise ReplayError(f"Model gave {original_value}, {candidate_value} on row {row!r}.")

    table = exp.to_identifier(schema.table, quoted=True).sql(dialect="duckdb")
    placeholders = ", ".join("?" for _ in row)
    try:
        with duckdb.connect(":memory:", config={"enable_external_access": "false"}) as db:
            # The original DDL checks that the model row is legal in DuckDB.
            db.execute(schema_sql)
            db.execute(f"INSERT INTO {table} VALUES ({placeholders})", list(row.values()))

            # Evaluate both SQL predicates on the unfiltered row, then execute
            # the submitted SELECTs to observe their actual projected outputs.
            original_where = original.where.sql(dialect="duckdb", comments=False)
            candidate_where = candidate.where.sql(dialect="duckdb", comments=False)
            truths = db.execute(
                f"SELECT ({original_where}), ({candidate_where}) FROM {table}"
            ).fetchall()
            original_rows = [list(values) for values in db.execute(original.sql).fetchall()]
            candidate_rows = [list(values) for values in db.execute(candidate.sql).fetchall()]
    except (duckdb.Error, SqlglotError) as error:
        raise ReplayError(f"DuckDB could not replay row {row!r}: {error}") from error

    # With one inserted row, a true predicate must return exactly that row's
    # projected values, preserving column order and repeats. False returns [].
    projected = [row[name] for name in original.projection]
    expected_original = [projected] if expected_truths[0] else []
    expected_candidate = [projected] if expected_truths[1] else []
    if (
        len(truths) != 1
        or truths[0][0] is not expected_truths[0]
        or truths[0][1] is not expected_truths[1]
        or original_rows != expected_original
        or candidate_rows != expected_candidate
    ):
        raise ReplayError(
            f"Replay mismatch on row {row!r}. Expected truths {expected_truths}, "
            f"rows {expected_original} / {expected_candidate}. "
            f"DuckDB returned truths {truths}, rows {original_rows} / {candidate_rows}."
        )

    original_truth, candidate_truth = truths[0]
    return Witness(
        row=row,
        original_truth=original_truth,
        candidate_truth=candidate_truth,
        original_rows=original_rows,
        candidate_rows=candidate_rows,
    )
