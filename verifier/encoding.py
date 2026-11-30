"""Translate the supported DuckDB SQL fragment into Z3 expressions."""

import operator
from collections.abc import Collection
from dataclasses import dataclass
from string import ascii_lowercase, ascii_uppercase

import duckdb
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.tokens import TokenType
import z3

from .contracts import EncodedQuery, InputError


_BIGINT_MIN = -(2**63)
_BIGINT_MAX = 2**63 - 1
_ASCII_LOWER = str.maketrans(ascii_uppercase, ascii_lowercase)
_COMPARISONS = {
    exp.EQ: operator.eq,
    exp.NEQ: operator.ne,
    exp.LT: operator.lt,
    exp.LTE: operator.le,
    exp.GT: operator.gt,
    exp.GTE: operator.ge,
}


@dataclass
class _PreparedSchema:
    table: str
    columns: dict[str, z3.ArithRef]
    schema_constraint: z3.BoolRef


@dataclass
class _EncodedSelect:
    projection: tuple[str, ...]
    predicate: z3.BoolRef
    predicate_nodes: int
    # Keep the submitted SQL and its WHERE tree for the DuckDB replay.
    sql: str
    where: exp.Expr


def _identifier_key(name: str) -> str:
    # DuckDB folds ASCII letters even in quoted names. Preserve the declared
    # spelling in the public column mapping and fold only for name resolution.
    return name.translate(_ASCII_LOWER)


def _require_only(node: exp.Expr, *allowed: str) -> None:
    """Reject extra SQLGlot clauses, ignoring unset/default parser flags."""
    for key, value in node.args.items():
        if value and key not in allowed:
            raise InputError(f"Unsupported {key} in {node.sql(dialect='duckdb')}")


def _parse_statement(sql: str) -> exp.Expr:
    """Parse one DuckDB statement and preserve the verifier's signed-literal rule."""
    try:
        # SQLGlot accepts some malformed DuckDB syntax, e.g. a doubled comma.
        # DuckDB checks the original text without executing the statement.
        if len(duckdb.extract_statements(sql)) != 1:
            raise InputError("Expected exactly one SQL statement.")
        dialect = sqlglot.Dialect.get_or_raise("duckdb")
        tokens = dialect.tokenize(sql)
        for index, token in enumerate(tokens):
            # SQLGlot drops unary plus. Allow +10, but do not silently turn +x into x.
            if token.token_type == TokenType.PLUS:
                next_token = tokens[index + 1] if index + 1 < len(tokens) else None
                if next_token is None or next_token.token_type != TokenType.NUMBER:
                    raise InputError("A plus sign is supported only on an integer literal.")
                if index > 0 and tokens[index - 1].token_type == TokenType.DASH:
                    raise InputError("An integer literal may have only one sign.")
        nodes = dialect.parser().parse(tokens, sql)
    except (duckdb.Error, SqlglotError) as error:
        raise InputError(f"Invalid DuckDB SQL: {error}") from error

    # SQLGlot can return an empty node or a comment after a trailing semicolon.
    statements = [
        node for node in nodes if node is not None and not isinstance(node, exp.Semicolon)
    ]
    if len(statements) != 1:
        raise InputError("Expected exactly one SQL statement.")
    return statements[0]


def _parse_schema(schema_sql: str) -> exp.Schema:
    create = _parse_statement(schema_sql)
    if not isinstance(create, exp.Create) or create.kind != "TABLE":
        raise InputError("Expected a CREATE TABLE statement.")
    _require_only(create, "this", "kind")
    definition = create.this
    if not isinstance(definition, exp.Schema) or not isinstance(definition.this, exp.Table):
        raise InputError("CREATE TABLE requires an explicit column list.")
    _require_only(definition.this, "this")
    return definition


def _column_checks(column: exp.ColumnDef) -> list[exp.Expr]:
    """Validate a column declaration and collect its inline CHECK predicates."""
    _require_only(column, "this", "kind", "constraints")
    dtype = column.kind
    if not isinstance(dtype, exp.DataType) or dtype.this != exp.DataType.Type.BIGINT:
        raise InputError(f"Column {column.name} must have type BIGINT.")
    _require_only(dtype, "this")

    not_null = False
    checks = []
    for constraint in column.constraints:
        kind = constraint.kind
        if isinstance(kind, exp.NotNullColumnConstraint):
            if kind.args.get("allow_null"):
                raise InputError(f"Column {column.name} must be declared NOT NULL.")
            _require_only(kind)
            not_null = True
        elif isinstance(kind, exp.CheckColumnConstraint):
            _require_only(kind, "this")
            checks.append(kind.this)
        else:
            raise InputError(f"Unsupported constraint on {column.name}: {constraint.sql()}")
    if not not_null:
        raise InputError(f"Column {column.name} must be declared NOT NULL.")
    return checks


def _resolve_column_key(column: exp.Expr, table: str, known_keys: Collection[str]) -> str:
    """Resolve a column reference using the same rules in SELECT, WHERE and CHECK."""
    if not isinstance(column, exp.Column) or not isinstance(column.this, exp.Identifier):
        raise InputError(f"Expected a column name, got {column.sql(dialect='duckdb')}.")
    _require_only(column, "this", "table")
    if column.table and _identifier_key(column.table) != _identifier_key(table):
        raise InputError(f"Column {column.sql()} does not belong to table {table}.")
    key = _identifier_key(column.name)
    if key not in known_keys:
        raise InputError(f"Unknown column {column.sql()} in table {table}.")
    return key


def _encode_integer(
    term: exp.Expr, table: str, symbols: dict[str, z3.ArithRef]
) -> z3.ArithRef:
    term = term.unnest()  # Parentheses only affect grouping.
    if isinstance(term, exp.Column):
        return symbols[_resolve_column_key(term, table, symbols)]

    negative = isinstance(term, exp.Neg)
    literal = term.this.unnest() if negative else term
    if not isinstance(literal, exp.Literal) or not literal.is_int:
        raise InputError(f"Expected a column or signed integer literal, got {term.sql()}.")
    digits = literal.this.lstrip("0") or "0"
    # Check the sign before testing the bounds: BIGINT_MIN has a larger
    # magnitude than BIGINT_MAX. Avoid converting arbitrarily long integers.
    if len(digits) <= 19:
        value = -int(digits) if negative else int(digits)
        if _BIGINT_MIN <= value <= _BIGINT_MAX:
            return z3.IntVal(value)
    raise InputError(f"Integer literal {term.sql()} is outside the signed BIGINT range.")


def _encode_predicate(
    predicate: exp.Expr, table: str, symbols: dict[str, z3.ArithRef]
) -> tuple[z3.BoolRef, int]:
    """Encode a CHECK or WHERE using symbols keyed by DuckDB identifier keys."""
    predicate = predicate.unnest()
    if isinstance(predicate, exp.Boolean):
        return z3.BoolVal(predicate.this), 1
    compare = _COMPARISONS.get(type(predicate))
    if compare is not None:
        left = _encode_integer(predicate.this, table, symbols)
        right = _encode_integer(predicate.expression, table, symbols)
        return compare(left, right), 3  # One comparison and two integer terms.
    if isinstance(predicate, exp.Not):
        child, nodes = _encode_predicate(predicate.this, table, symbols)
        return z3.Not(child), nodes + 1
    if isinstance(predicate, (exp.And, exp.Or)):
        left, left_nodes = _encode_predicate(predicate.this, table, symbols)
        right, right_nodes = _encode_predicate(predicate.expression, table, symbols)
        combine = z3.And if isinstance(predicate, exp.And) else z3.Or
        return combine(left, right), left_nodes + right_nodes + 1
    raise InputError(f"Unsupported predicate: {predicate.sql(dialect='duckdb')}")


def _encode_schema(schema_sql: str) -> _PreparedSchema:
    """Bind table columns, then encode their BIGINT bounds and all row-local CHECKs."""
    definition = _parse_schema(schema_sql)
    table = definition.this.name
    columns = {}
    symbols = {}
    checks = []

    # Bind every column before translating CHECKs: an inline or table CHECK
    # can refer to a column declared later in the same CREATE TABLE.
    for item in definition.expressions:
        if isinstance(item, exp.ColumnDef):
            key = _identifier_key(item.name)
            if key in symbols:
                raise InputError(f"Duplicate column {item.name} in table {table}.")
            checks.extend(_column_checks(item))
            symbol = z3.Int(item.name)
            columns[item.name] = symbol
            symbols[key] = symbol
        else:
            # SQLGlot wraps a named table constraint in a Constraint node.
            table_constraints = item.expressions if isinstance(item, exp.Constraint) else [item]
            for constraint in table_constraints:
                if not isinstance(constraint, exp.CheckColumnConstraint):
                    raise InputError(f"Unsupported table constraint: {constraint.sql()}")
                _require_only(constraint, "this")
                checks.append(constraint.this)
    if not columns:
        raise InputError(f"Table {table} must declare at least one BIGINT NOT NULL column.")

    # Z3 integers are unbounded. Even columns absent from every CHECK (such
    # as row_id) must stay within the range DuckDB can actually store.
    constraints = []
    for symbol in columns.values():
        constraints.extend([symbol >= _BIGINT_MIN, symbol <= _BIGINT_MAX])
    for check in checks:
        condition, _ = _encode_predicate(check, table, symbols)
        constraints.append(condition)
    return _PreparedSchema(table, columns, z3.And(*constraints))


def _encode_select(schema: _PreparedSchema, query_sql: str) -> _EncodedSelect:
    """Bind a SELECT to the schema and count its WHERE nodes before simplification."""
    query = _parse_statement(query_sql)
    if not isinstance(query, exp.Select):
        raise InputError("Expected a single SELECT query.")
    # Clauses such as DISTINCT, JOIN and LIMIT affect the result even when
    # the WHERE predicate stays the same. Only encode the supported shape.
    _require_only(query, "expressions", "from_", "where")
    source = query.args.get("from_")
    if source is None or not isinstance(source.this, exp.Table):
        raise InputError(f"SELECT must read directly FROM table {schema.table}.")
    table = source.this
    _require_only(source, "this")
    _require_only(table, "this")
    if not isinstance(table.this, exp.Identifier):
        raise InputError(f"Expected a table name in FROM, got {table.sql()}.")
    if _identifier_key(table.name) != _identifier_key(schema.table):
        raise InputError(f"Expected table {schema.table} in FROM, got {table.sql()}.")
    where = query.args.get("where")
    if where is None:
        raise InputError("SELECT requires an explicit WHERE predicate. Use WHERE TRUE for all rows.")

    # Keep each output column in its original position, including repeats.
    # Store the declared spelling so row_id and jobs.ROW_ID compare equally.
    names_by_key = {_identifier_key(name): name for name in schema.columns}
    projection = []
    for output in query.expressions:
        key = _resolve_column_key(output.unnest(), schema.table, names_by_key)
        projection.append(names_by_key[key])
    if not projection:
        raise InputError("SELECT must list at least one output column.")

    # Reuse the symbols already present in the schema's CHECK expressions.
    symbols = {key: schema.columns[name] for key, name in names_by_key.items()}
    predicate, nodes = _encode_predicate(where.this, schema.table, symbols)
    return _EncodedSelect(
        projection=tuple(projection),
        predicate=predicate,
        predicate_nodes=nodes,
        sql=query_sql,
        where=where.this,
    )


def encode_query(schema_sql: str, query_sql: str) -> EncodedQuery:
    """Encode one query for evaluation. Unsupported SQL raises InputError."""
    schema = _encode_schema(schema_sql)
    query = _encode_select(schema, query_sql)
    return EncodedQuery(
        columns=schema.columns,
        schema_constraint=schema.schema_constraint,
        predicate=query.predicate,
        predicate_nodes=query.predicate_nodes,
    )
