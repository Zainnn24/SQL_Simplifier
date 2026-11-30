"""Types shared with the LLM pipeline and evaluation code."""

from typing import Literal, TypedDict

import z3


class InputError(ValueError):
    """A schema or query is malformed or outside the supported SQL fragment."""


class EncodedQuery(TypedDict):
    columns: dict[str, z3.ArithRef]
    schema_constraint: z3.BoolRef
    predicate: z3.BoolRef
    predicate_nodes: int


class ValidationResult(TypedDict):
    status: Literal["READY", "INVALID_INPUT", "UNSAT_SCHEMA", "INCONCLUSIVE"]
    original_nodes: int | None
    diagnostic: str | None


class Witness(TypedDict):
    row: dict[str, int]
    original_truth: bool
    candidate_truth: bool
    original_rows: list[list[int]]
    candidate_rows: list[list[int]]


CheckStatus = Literal[
    "EQUIVALENT",
    "DIFFERENT",
    "INVALID_INPUT",
    "INVALID_CANDIDATE",
    "UNSAT_SCHEMA",
    "INCONCLUSIVE",
    "REPLAY_ERROR",
]


class CheckResult(TypedDict):
    status: CheckStatus
    original_nodes: int | None
    candidate_nodes: int | None
    diagnostic: str | None
    witness: Witness | None
