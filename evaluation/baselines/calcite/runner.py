"""Run and score one Calcite candidate per benchmark task."""

from collections.abc import Mapping
from time import perf_counter
from typing import Literal, TypedDict, cast

from verifier import CheckResult, ValidationResult, validate_input, verify

from .adapter import CalciteAdapter, CalciteAdapterError


class CalciteRun(TypedDict):
    """One baseline record with the verifier results and timings from D5."""

    task_id: str
    split: Literal["dev", "test"]
    preflight_result: ValidationResult
    candidate_sql: str | None
    check_result: CheckResult | None
    accepted: bool
    diagnostic: str | None
    attempt_elapsed_ms: float | None
    elapsed_ms: float
    generation_elapsed_ms: float | None
    verification_elapsed_ms: float | None


def run_calcite_case(
    task: Mapping[str, object],
    adapter: CalciteAdapter,
    *,
    timeout_ms: int,
) -> CalciteRun:
    """Preflight the task and verify one candidate using the warmed worker.

    Measure the whole run from preflight and the attempt from generation.
    Accept only an equivalent candidate with fewer WHERE nodes.
    """
    # Use the same outer timing boundary as the archived Terra run.
    started = perf_counter()
    schema_sql = cast(str, task["schema_sql"])
    original_sql = cast(str, task["original_sql"])
    preflight = validate_input(schema_sql, original_sql, timeout_ms=timeout_ms)
    result: CalciteRun = {
        "task_id": cast(str, task["task_id"]),
        "split": cast(Literal["dev", "test"], task["split"]),
        "preflight_result": preflight,
        "candidate_sql": None,
        "check_result": None,
        "accepted": False,
        "diagnostic": None,
        "attempt_elapsed_ms": None,
        "elapsed_ms": 0.0,
        "generation_elapsed_ms": None,
        "verification_elapsed_ms": None,
    }
    if preflight["status"] == "READY":
        attempt_started = perf_counter()
        try:
            candidate = adapter.simplify(schema_sql, original_sql)
        except CalciteAdapterError as error:
            result["diagnostic"] = str(error)
            result["generation_elapsed_ms"] = _elapsed_ms(attempt_started)
        else:
            verification_started = perf_counter()
            result["generation_elapsed_ms"] = (verification_started - attempt_started) * 1000
            checked = verify(schema_sql, original_sql, candidate, timeout_ms=timeout_ms)
            result["verification_elapsed_ms"] = _elapsed_ms(verification_started)
            result["candidate_sql"] = candidate
            result["check_result"] = checked
            # An equivalent candidate can have the same size as the original.
            result["accepted"] = (
                checked["status"] == "EQUIVALENT"
                and cast(int, checked["candidate_nodes"]) < cast(int, checked["original_nodes"])
            )
        result["attempt_elapsed_ms"] = _elapsed_ms(attempt_started)
    result["elapsed_ms"] = _elapsed_ms(started)
    return result


def _elapsed_ms(started: float) -> float:
    return (perf_counter() - started) * 1000
