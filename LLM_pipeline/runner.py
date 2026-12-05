import json
from time import perf_counter
from typing import TextIO

from .journal import RunJournal
from .logs import write_record
from .model import ModelRequestError
from .prompt import build_prompt, extract_candidate


_STOP_STATUSES = {"INVALID_INPUT", "UNSAT_SCHEMA", "INCONCLUSIVE", "REPLAY_ERROR"}
_INTERRUPTED = "The runner stopped before it recorded the completed outcome."


def run_task(
    task: dict, config: dict, *, repeat: int, model, validate_input, verify,
    log: TextIO | RunJournal,
) -> dict:
    started = perf_counter()
    identity = {
        "run_id": f"{config['config_id']}-{task['task_id']}-r{repeat}",
        "task_id": task["task_id"],
        "split": task["split"],
        "repeat": repeat,
        "config_id": config["config_id"],
    }
    schema_sql = task["schema_sql"]
    original_sql = task["original_sql"]
    timeout_ms = config["solver_timeout_ms"]
    preflight = validate_input(schema_sql, original_sql, timeout_ms=timeout_ms)
    journaled = isinstance(log, RunJournal)
    if journaled:
        write_record(
            log, identity, "preflight", preflight_result=preflight,
            elapsed_ms=(perf_counter() - started) * 1000,
        )
    feedback = None
    attempts = []
    terminal_reason = preflight["status"]

    if terminal_reason == "READY":
        prompt = build_prompt(schema_sql, original_sql)
        for attempt_no in range(1, config["max_model_calls"] + 1):
            attempt_started = perf_counter()
            request = prompt if feedback is None else f"{prompt}\n\n{feedback}"
            if journaled:
                write_record(log, identity, "dispatch", attempt_no=attempt_no, feedback=feedback)
            try:
                response = model.generate(request)
            except Exception as error:
                response = error.response if isinstance(error, ModelRequestError) else None
                outcome = "API_ERROR"
                diagnostic = str(error) or type(error).__name__
                candidate = check = None
            else:
                candidate = extract_candidate(response.raw_response)
                if journaled:
                    write_record(
                        log, identity, "response", attempt_no=attempt_no, feedback=feedback,
                        candidate_sql=candidate, **_response_fields(response),
                        elapsed_ms=(perf_counter() - attempt_started) * 1000,
                    )
                if candidate is None:
                    outcome = "OUTPUT_ERROR"
                    diagnostic = "Return one complete SELECT statement as SQL."
                    check = None
                else:
                    outcome, diagnostic = "CHECKED", None
                    check = verify(schema_sql, original_sql, candidate, timeout_ms=timeout_ms)

            attempt = write_record(
                log, identity, "attempt", attempt_no=attempt_no, outcome=outcome,
                candidate_sql=candidate, check_result=check, diagnostic=diagnostic,
                feedback=feedback, **_response_fields(response),
                elapsed_ms=(perf_counter() - attempt_started) * 1000,
            )
            attempts.append(attempt)
            terminal_reason = _stop_reason(attempt)
            if terminal_reason is not None:
                break
            feedback = diagnostic if check is None else _retry_feedback(candidate, check)
        else:
            terminal_reason = "BUDGET_EXHAUSTED"

    return _finish(
        log, identity, preflight, attempts, terminal_reason, original_sql,
        elapsed_ms=(perf_counter() - started) * 1000,
    )


def _response_fields(response) -> dict:
    return {
        "raw_response": response.raw_response if response is not None else None,
        "input_tokens": response.input_tokens if response is not None else None,
        "output_tokens": response.output_tokens if response is not None else None,
    }


def _stop_reason(attempt: dict) -> str | None:
    outcome = attempt["outcome"]
    if outcome in {"API_ERROR", "INCOMPLETE"}:
        return outcome
    if outcome == "CHECKED":
        check = attempt["check_result"]
        if check["status"] in _STOP_STATUSES:
            return check["status"]
        if check["status"] == "EQUIVALENT" and check["candidate_nodes"] < check["original_nodes"]:
            return "ACCEPTED"
    return None


def _finish(log, identity, preflight, attempts, reason, original_sql, *, elapsed_ms):
    selected_sql = None
    diagnostic = preflight["diagnostic"]
    if reason == "ACCEPTED":
        selected_sql = attempts[-1]["candidate_sql"]
    elif reason == "BUDGET_EXHAUSTED":
        selected_sql = original_sql
    elif reason == "INCOMPLETE":
        diagnostic = _INTERRUPTED
    elif attempts:
        last = attempts[-1]
        diagnostic = (last["check_result"] or last)["diagnostic"]

    totals = {}
    complete = True
    for key in ("input_tokens", "output_tokens"):
        known = [attempt[key] for attempt in attempts if attempt[key] is not None]
        totals[key] = sum(known) if known or not attempts else None
        complete = complete and len(known) == len(attempts)

    result = dict(
        preflight_result=preflight, terminal_reason=reason, accepted=reason == "ACCEPTED",
        selected_sql=selected_sql, calls_used=len(attempts), **totals,
        token_accounting_complete=complete, elapsed_ms=elapsed_ms, diagnostic=diagnostic,
    )
    write_record(log, identity, "run_end", **result)
    return result


def recover_run(log: RunJournal, task: dict, config: dict) -> dict:
    """Close an interrupted run using only its committed records."""
    if log.run_end is not None:
        return log.run_end
    preflight, *events = log.events
    identity = {key: preflight[key] for key in ("run_id", "task_id", "split", "repeat", "config_id")}
    attempts = [record for record in events if record["record_type"] == "attempt"]
    last = events[-1] if events else preflight
    if last["record_type"] in {"dispatch", "response"}:
        attempts.append(write_record(
            log, identity, "attempt", attempt_no=last["attempt_no"], outcome="INCOMPLETE",
            raw_response=last.get("raw_response"), candidate_sql=last.get("candidate_sql"),
            check_result=None, diagnostic=_INTERRUPTED, feedback=last["feedback"],
            input_tokens=last.get("input_tokens"), output_tokens=last.get("output_tokens"),
            elapsed_ms=last.get("elapsed_ms", 0),
        ))

    result = preflight["preflight_result"]
    reason = result["status"]
    if reason == "READY":
        decisive = _stop_reason(attempts[-1]) if attempts else None
        if decisive is not None:
            reason = decisive
        else:
            reason = "BUDGET_EXHAUSTED" if len(attempts) == config["max_model_calls"] else "INCOMPLETE"
    return _finish(
        log, identity, result, attempts, reason, task["original_sql"],
        elapsed_ms=preflight["elapsed_ms"] + sum(record["elapsed_ms"] for record in attempts),
    )


def _retry_feedback(candidate: str, check: dict) -> str:
    if check["status"] == "DIFFERENT":
        witness = check["witness"]
        row = ", ".join(f"{column}={value}" for column, value in witness["row"].items())
        return (
            f"Your candidate {candidate} changes the result on a legal row with {row}. "
            f"Original truth={json.dumps(witness['original_truth'])}, "
            f"candidate truth={json.dumps(witness['candidate_truth'])}. "
            f"Original rows={witness['original_rows']}, candidate rows={witness['candidate_rows']}. "
            "Revise the query to preserve row selection and reduce predicate size."
        )
    if check["status"] == "EQUIVALENT":
        return (
            f"Your candidate has {check['candidate_nodes']} predicate nodes and the original "
            f"has {check['original_nodes']}. Return a strictly smaller equivalent query."
        )
    if check["status"] == "INVALID_CANDIDATE":
        return f"{check['diagnostic']} Return one complete SELECT using the allowed syntax."
    raise ValueError(f"Unexpected verifier status: {check['status']!r}")
