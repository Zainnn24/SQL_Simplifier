"""Connect supported SQL predicates to a reusable Calcite worker."""

import json
import subprocess
from collections.abc import Sequence
from string import ascii_lowercase, ascii_uppercase
from typing import BinaryIO

from sqlglot import exp, parse_one
from sqlglot.errors import SqlglotError


_ASCII_FOLD = str.maketrans(ascii_uppercase, ascii_lowercase)
_OPERATORS = {
    exp.EQ: "eq", exp.NEQ: "ne", exp.LT: "lt", exp.LTE: "le",
    exp.GT: "gt", exp.GTE: "ge", exp.And: "and", exp.Or: "or", exp.Not: "not",
}
_SQL_OPERATORS = {name: node_type for node_type, name in _OPERATORS.items()}


class CalciteAdapterError(RuntimeError):
    """Report a translation or worker failure without inventing a verifier verdict."""


def _encode(node: exp.Expr, positions: dict[str, int]) -> list:
    node = node.unnest()
    if isinstance(node, exp.Column):
        key = node.name.translate(_ASCII_FOLD)
        if key not in positions:
            raise CalciteAdapterError(f"Unknown column in Calcite input: {node.sql()}")
        return ["column", positions[key]]
    if isinstance(node, exp.Boolean):
        return ["boolean", node.this]

    negative = isinstance(node, exp.Neg)
    literal = node.this.unnest() if negative else node
    if isinstance(literal, exp.Literal) and literal.is_int:
        digits = literal.this.lstrip("0") or "0"
        # Send integer literals as decimal text so neither side rounds BIGINT endpoints.
        return ["integer", "-" + digits if negative and digits != "0" else digits]

    operator = _OPERATORS.get(type(node))
    if operator == "not":
        return [operator, _encode(node.this, positions)]
    if operator is not None:
        return [operator, _encode(node.this, positions), _encode(node.expression, positions)]
    raise CalciteAdapterError(f"Unsupported Calcite input: {node.sql()}")


def _decode(node: list, columns: list[exp.Identifier]) -> exp.Expr:
    if not isinstance(node, list) or not node or not isinstance(node[0], str):
        raise CalciteAdapterError("Expected a predicate from the Calcite worker.")
    operator, *arguments = node
    if operator == "column" and len(arguments) == 1:
        index = arguments[0]
        if type(index) is int and 0 <= index < len(columns):
            return exp.Column(this=columns[index].copy())
        raise CalciteAdapterError(f"Invalid column index from Calcite: {index}")
    if operator == "integer" and len(arguments) == 1 and isinstance(arguments[0], str):
        try:
            return exp.Literal.number(str(int(arguments[0])))
        except ValueError as error:
            raise CalciteAdapterError(f"Invalid integer from Calcite: {arguments[0]}") from error
    if operator == "boolean" and len(arguments) == 1 and type(arguments[0]) is bool:
        return exp.Boolean(this=arguments[0])

    node_type = _SQL_OPERATORS.get(operator)
    if node_type is not None:
        operands = [_decode(argument, columns) for argument in arguments]
        if operator == "not" and len(operands) == 1:
            return exp.Not(this=exp.Paren(this=operands[0]))
        if operator in {"and", "or"} and len(operands) >= 2:
            # Rex may flatten AND and OR. Rebuild the binary SQL tree with
            # explicit grouping so a nested OR keeps its original scope.
            result = operands[0]
            for operand in operands[1:]:
                result = node_type(this=result, expression=operand)
            return exp.Paren(this=result)
        if operator not in {"not", "and", "or"} and len(operands) == 2:
            return node_type(this=operands[0], expression=operands[1])
    raise CalciteAdapterError(f"Unsupported Calcite response operator: {operator}")


class CalciteAdapter:
    """Manage one JVM process across warm-up and timed cases."""

    def __init__(self) -> None:
        self._process: subprocess.Popen[bytes] | None = None
        self.runtime: dict[str, str] = {}

    def start(self, command: Sequence[str]) -> None:
        """Launch the Java worker and wait until it is ready for JSONL requests."""
        if self._process is not None:
            raise CalciteAdapterError("A Calcite worker is already open.")
        try:
            # Standard output is the response channel. Java diagnostics go
            # to the inherited stderr and cannot block an unread pipe.
            self._process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
            )
        except OSError as error:
            raise CalciteAdapterError(f"Could not start Calcite: {error}") from error
        try:
            _, stdout = self._streams()
            message = self._read_message(stdout)
            if message.get("ready") is not True or not isinstance(message.get("java_version"), str):
                raise CalciteAdapterError("Calcite did not send its ready message.")
            self.runtime = {"java_version": message["java_version"]}
        except (CalciteAdapterError, KeyboardInterrupt):
            self.close()
            raise

    def simplify(self, schema_sql: str, original_sql: str) -> str:
        """Send the typed WHERE and CHECK predicates to Calcite.

        Return a complete candidate SELECT using the original table and ordered
        projection with the predicate returned by the worker.
        """
        return self._rewrite(schema_sql, original_sql, apply_rules=True)

    def round_trip(self, schema_sql: str, original_sql: str) -> str:
        """Exercise both translations on a development case before applying rules."""
        return self._rewrite(schema_sql, original_sql, apply_rules=False)

    def _rewrite(self, schema_sql: str, original_sql: str, *, apply_rules: bool) -> str:
        try:
            ddl = parse_one(schema_sql, read="duckdb")
            query = parse_one(original_sql, read="duckdb")
        except SqlglotError as error:
            raise CalciteAdapterError(f"Could not parse the Calcite input: {error}") from error
        if not isinstance(ddl, exp.Create) or not isinstance(ddl.this, exp.Schema):
            raise CalciteAdapterError("Expected a schema with declared columns.")
        where = query.args.get("where")
        if not isinstance(query, exp.Select) or not isinstance(where, exp.Where):
            raise CalciteAdapterError("Expected one SELECT with a WHERE predicate.")

        columns = [item.this for item in ddl.this.expressions if isinstance(item, exp.ColumnDef)]
        # Match DuckDB's ASCII name resolution, including quoted identifiers.
        # The declaration order gives WHERE and every CHECK the same Rex inputs.
        positions = {column.name.translate(_ASCII_FOLD): i for i, column in enumerate(columns)}
        checks = [_encode(check.this, positions) for check in ddl.this.find_all(exp.CheckColumnConstraint)]
        request = {
            "column_count": len(columns),
            "checks": checks,
            "predicate": _encode(where.this, positions),
            "apply_rules": apply_rules,
        }

        stdin, stdout = self._streams()
        try:
            stdin.write((json.dumps(request) + "\n").encode("utf-8"))
            stdin.flush()
        except OSError as error:
            raise CalciteAdapterError(f"Could not send a request to Calcite: {error}") from error
        reply = self._read_message(stdout)
        if "error" in reply:
            raise CalciteAdapterError(f"Calcite could not translate the predicate: {reply['error']}")
        if not apply_rules and reply.get("checks") != checks:
            raise CalciteAdapterError("CHECK predicates changed during the SQL/Rex round trip.")
        # Only the WHERE subtree comes from Calcite. Reuse the SELECT's
        # existing source and projection to keep the verifier's query shape.
        query.set("where", exp.Where(this=_decode(reply.get("predicate"), columns)))
        return query.sql(dialect="duckdb")

    def _streams(self) -> tuple[BinaryIO, BinaryIO]:
        process = self._process
        if process is None or process.stdin is None or process.stdout is None:
            raise CalciteAdapterError("Start the Calcite worker before sending a request.")
        return process.stdin, process.stdout

    @staticmethod
    def _read_message(stdout: BinaryIO) -> dict:
        try:
            line = stdout.readline()
            if not line:
                raise CalciteAdapterError("The Calcite worker closed its response stream.")
            message = json.loads(line)
        except (OSError, ValueError) as error:
            raise CalciteAdapterError(f"Could not read a Calcite response: {error}") from error
        if not isinstance(message, dict):
            raise CalciteAdapterError("Expected a JSON object from the Calcite worker.")
        return message

    def close(self) -> None:
        """Stop the Java worker and release its streams."""
        process, self._process = self._process, None
        if process is None:
            return
        try:
            if process.stdin is not None:
                process.stdin.close()
        except OSError:
            pass  # The worker may already have closed its request stream.
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        finally:
            if process.stdout is not None:
                process.stdout.close()
