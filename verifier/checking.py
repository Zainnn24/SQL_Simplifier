"""Preflight and candidate checking over the shared SQL encoding."""

from typing import Literal

import z3

from ._replay import ReplayError, replay_counterexample
from .contracts import CheckResult, CheckStatus, InputError, ValidationResult, Witness
from .encoding import _EncodedSelect, _PreparedSchema, _encode_schema, _encode_select


def _validate_timeout_ms(timeout_ms: int) -> None:
    # Z3 takes an unsigned 32-bit timeout in milliseconds. Zero disables it.
    if type(timeout_ms) is not int or not 0 < timeout_ms < 2**32:
        raise ValueError("timeout_ms must be an integer from 1 to 4294967295.")


def _schema_solver(schema: _PreparedSchema, *, timeout_ms: int) -> z3.Solver:
    """Start each solver check with the same legal rows and its own time allowance."""
    _validate_timeout_ms(timeout_ms)
    solver = z3.Solver(ctx=schema.schema_constraint.ctx)
    solver.set(timeout=timeout_ms)
    solver.add(schema.schema_constraint)
    return solver


def _check_schema(
    schema: _PreparedSchema, *, timeout_ms: int
) -> tuple[z3.CheckSatResult, str | None]:
    """Check whether the schema admits a row and explain an unknown result."""
    # BIGINT bounds and CHECK constraints define a legal row. A query's WHERE
    # may reject every row even when the schema itself is satisfiable.
    solver = _schema_solver(schema, timeout_ms=timeout_ms)
    outcome = solver.check()
    if outcome == z3.unknown:
        # Preserve Z3's reason (for example, a timeout) for the caller's diagnostic.
        return outcome, solver.reason_unknown()
    return outcome, None


def _schema_problem(
    schema: _PreparedSchema, *, timeout_ms: int
) -> tuple[Literal["UNSAT_SCHEMA", "INCONCLUSIVE"], str] | None:
    """Give preflight and candidate checking the same schema failure statuses."""
    outcome, reason = _check_schema(schema, timeout_ms=timeout_ms)
    if outcome == z3.sat:
        return None
    if outcome == z3.unsat:
        return "UNSAT_SCHEMA", "No row satisfies the schema constraints."
    return "INCONCLUSIVE", reason or "Z3 could not determine whether the schema admits a row."


def validate_input(
    schema_sql: str, original_sql: str, *, timeout_ms: int
) -> ValidationResult:
    """Validate the source SQL and give the schema solver check up to timeout_ms."""
    # Validate both inputs before solving. Even a contradictory schema can
    # have a malformed query, which the caller needs to see as INVALID_INPUT.
    try:
        schema = _encode_schema(schema_sql)
        original = _encode_select(schema, original_sql)
    except InputError as error:
        return ValidationResult(status="INVALID_INPUT", original_nodes=None, diagnostic=str(error))

    # The WHERE size is known for every solver outcome. Only the schema goes
    # to the solver, so WHERE FALSE can still be a valid input.
    nodes = original.predicate_nodes
    problem = _schema_problem(schema, timeout_ms=timeout_ms)
    if problem is None:
        return ValidationResult(status="READY", original_nodes=nodes, diagnostic=None)
    status, diagnostic = problem
    return ValidationResult(status=status, original_nodes=nodes, diagnostic=diagnostic)


def _check_result(
    status: CheckStatus,
    original: _EncodedSelect | None = None,
    candidate: _EncodedSelect | None = None,
    *,
    diagnostic: str | None = None,
    witness: Witness | None = None,
) -> CheckResult:
    """Report the size of each predicate as soon as its encoding is available."""
    return CheckResult(
        status=status,
        original_nodes=original.predicate_nodes if original is not None else None,
        candidate_nodes=candidate.predicate_nodes if candidate is not None else None,
        diagnostic=diagnostic,
        witness=witness,
    )


def verify(
    schema_sql: str, original_sql: str, candidate_sql: str, *, timeout_ms: int
) -> CheckResult:
    """Preflight the original, then encode the candidate against the same schema.

    Compare ordered projections, solve for predicate disagreement and confirm any
    distinguishing row by replaying both queries in DuckDB.
    """
    try:
        schema = _encode_schema(schema_sql)
        original = _encode_select(schema, original_sql)
    except InputError as error:
        return _check_result("INVALID_INPUT", diagnostic=str(error))

    # If no legal row exists, every disagreement formula is unsatisfiable.
    # Check the schema first so that case gets its own verdict.
    problem = _schema_problem(schema, timeout_ms=timeout_ms)
    if problem is not None:
        status, diagnostic = problem
        return _check_result(status, original, diagnostic=diagnostic)

    try:
        candidate = _encode_select(schema, candidate_sql)
    except InputError as error:
        return _check_result("INVALID_CANDIDATE", original, diagnostic=str(error))
    if candidate.projection != original.projection:
        return _check_result(
            "INVALID_CANDIDATE", original, candidate,
            diagnostic=f"Expected output columns {original.projection}, got {candidate.projection}.",
        )

    # Both predicates refer to the same symbolic row. XOR asks whether
    # exactly one WHERE keeps it. UNSAT proves agreement on every legal row.
    solver = _schema_solver(schema, timeout_ms=timeout_ms)
    solver.add(z3.Xor(original.predicate, candidate.predicate))
    outcome = solver.check()
    if outcome == z3.unsat:
        return _check_result("EQUIVALENT", original, candidate)
    if outcome == z3.unknown:
        return _check_result(
            "INCONCLUSIVE", original, candidate,
            diagnostic=solver.reason_unknown() or "Z3 could not decide predicate disagreement.",
        )

    # SAT gives a proposed counterexample. Only return DIFFERENT if DuckDB
    # confirms both predicate truth values and the two projected outputs.
    try:
        witness = replay_counterexample(schema_sql, schema, original, candidate, solver.model())
    except ReplayError as error:
        return _check_result(
            "REPLAY_ERROR", original, candidate,
            diagnostic=(
                f"{error}\nschema_sql={schema_sql!r}\noriginal_sql={original_sql!r}"
                f"\ncandidate_sql={candidate_sql!r}\ntimeout_ms={timeout_ms}"
            ),
        )
    return _check_result("DIFFERENT", original, candidate, witness=witness)
