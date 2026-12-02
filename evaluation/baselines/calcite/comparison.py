"""Compare Calcite results with the archived Terra runs."""

import hashlib
import json
from collections import Counter
from collections.abc import Sequence
from math import ceil
from pathlib import Path
from statistics import median

from .runner import CalciteRun


_REPEATS = (1, 2, 3)
_TASKS_PER_REPEAT = 80


def compare_with_terra(
    calcite_runs: Sequence[CalciteRun],
    *,
    manifest: Path,
    terra_logs: Path,
    terra_config: Path,
    terra_score: Path,
) -> dict:
    """Reconcile the archived scores and pair cases by task ID and repeat.

    Use the existing evaluation scorer to check the Terra run inventory.
    Read the first attempt and terminal record for the paired metrics.
    """
    # The evaluation scorer is part of the integrated checkout with the archive.
    # Keep the baseline runner usable on its own for development cases.
    from evaluation.scorer import score_logs

    score = score_logs(
        manifest, terra_logs, config_paths=[terra_config],
        split="test", repeats=_REPEATS, expected_tasks_per_repeat=_TASKS_PER_REPEAT,
    )
    if not score["integrity"]["complete"]:
        issue = score["integrity"]["issues"][0]
        raise ValueError(f"Archived Terra logs failed scoring: {issue}")
    archived = json.loads(terra_score.read_bytes())
    for field in ("sources", "repetitions", "family_groups", "category_groups"):
        if score[field] != archived[field]:
            raise ValueError(f"Terra {field} differs from the archived score.")

    by_task = {run["task_id"]: run for run in calcite_runs}
    expected_ids = {run["task_id"] for run in score["runs"]}
    if (
        len(by_task) != len(calcite_runs)
        or set(by_task) != expected_ids
        or any(run["split"] != "test" for run in calcite_runs)
    ):
        raise ValueError("Expected one Calcite result for each of the frozen test tasks.")

    first, ends = _read_attempts_and_ends(terra_logs, score["sources"]["logs"])
    # Calcite sends one candidate per task. Reuse that result at each Terra
    # repeat so the same tasks and source node counts underlie each comparison.
    pairs = [
        _pair(run, by_task[run["task_id"]], first.get(run["run_id"]), ends[run["run_id"]])
        for run in score["runs"]
    ]
    repeats, families = [], []
    for repeat in _REPEATS:
        rows = [row for row in pairs if row["repeat"] == repeat]
        repeats.append({"repeat": repeat, **_summarize_group(rows)})
        for family in sorted({row["family"] for row in rows}):
            cases = [row for row in rows if row["family"] == family]
            families.append({"repeat": repeat, "family": family, **_summarize_group(cases)})
    return {
        "format_version": "calcite-comparison-v1",
        "terra_integrity": score["integrity"],
        "terra_sources": score["sources"],
        "repetitions": repeats,
        "family_groups": families,
        "pairs": pairs,
    }


def _read_attempts_and_ends(logs: Path, sources: list[dict]) -> tuple[dict, dict]:
    first, ends = {}, {}
    for source in sources:
        path = logs / source["file"] if logs.is_dir() else logs
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise ValueError(f"A Terra trace changed after scoring: {path}")
        for line in data.decode("utf-8-sig").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if record["record_type"] == "attempt" and record["attempt_no"] == 1:
                first[record["run_id"]] = record
            elif record["record_type"] == "run_end":
                ends[record["run_id"]] = record
    return first, ends


def _pair(terra: dict, calcite: CalciteRun, first: dict | None, end: dict) -> dict:
    original_nodes = end["preflight_result"]["original_nodes"]
    if type(original_nodes) is not int or original_nodes < 1:
        raise ValueError(f"Missing source node count for {terra['task_id']}.")
    calcite_preflight = calcite["preflight_result"]
    calcite_check = calcite["check_result"] or {}
    for result in (calcite_preflight, calcite_check):
        nodes = result.get("original_nodes")
        if nodes is not None and nodes != original_nodes:
            raise ValueError(f"Source node count differs for {terra['task_id']}.")
    calcite_status = calcite_check.get("status") or (
        "ADAPTER_ERROR" if calcite_preflight["status"] == "READY" else calcite_preflight["status"]
    )
    first_check = (first or {}).get("check_result") or {}
    final_reduction = terra["reduction"] or {}
    return {
        "task_id": terra["task_id"],
        "family": terra["family"],
        "repeat": terra["repeat"],
        "terra_run_id": terra["run_id"],
        "original_nodes": original_nodes,
        "calcite": {
            "status": calcite_status,
            "equivalent": calcite_status == "EQUIVALENT",
            "accepted": calcite["accepted"],
            "candidate_nodes": calcite_check.get("candidate_nodes"),
            "elapsed_ms": calcite["elapsed_ms"],
            "attempt_elapsed_ms": calcite["attempt_elapsed_ms"],
            "generation_elapsed_ms": calcite["generation_elapsed_ms"],
            "verification_elapsed_ms": calcite["verification_elapsed_ms"],
        },
        "terra_first": {
            "status": first_check.get("status") or (first or {}).get("outcome", "NO_ATTEMPT"),
            "equivalent": terra["first_equivalence"],
            "accepted": terra["first_simplification"],
            "candidate_nodes": first_check.get("candidate_nodes"),
            "elapsed_ms": (first or {}).get("elapsed_ms"),
            "calls": int(first is not None),
            "input_tokens": first["input_tokens"] if first is not None else 0,
            "output_tokens": first["output_tokens"] if first is not None else 0,
        },
        "terra_final": {
            "status": end["terminal_reason"],
            "equivalent": terra["final_simplification"],
            "accepted": terra["final_simplification"],
            "candidate_nodes": final_reduction.get("accepted_nodes"),
            "elapsed_ms": end["elapsed_ms"],
            "calls": end["calls_used"],
            "input_tokens": end["input_tokens"],
            "output_tokens": end["output_tokens"],
        },
    }


def _timing(values: list[float | None]) -> dict:
    samples = sorted(value for value in values if value is not None)
    return {
        "observed": len(samples),
        "scheduled": len(values),
        "median_ms": median(samples) if samples else None,
        "p95_ms": samples[ceil(0.95 * len(samples)) - 1] if samples else None,
    }


def _summarize_method(rows: list[dict], method: str) -> dict:
    results = [row[method] for row in rows]
    # Keep all scheduled tasks in both reduction denominators. An invalid
    # or non-smaller candidate contributes zero nodes removed.
    original = [row["original_nodes"] for row in rows]
    removed = [
        before - result["candidate_nodes"] if result["accepted"] else 0
        for before, result in zip(original, results)
    ]
    metrics = {
        "equivalent": sum(item["equivalent"] for item in results),
        "strict_simplification": sum(item["accepted"] for item in results),
        "outcomes": dict(Counter(item["status"] for item in results)),
        "original_nodes_total": sum(original),
        "nodes_removed_total": sum(removed),
        "total_percent_reduction": 100 * sum(removed) / sum(original),
        "mean_percent_reduction": sum(100 * delta / before for delta, before in zip(removed, original))
        / len(rows),
        "latency": {
            field: _timing([item[field] for item in results])
            for field in results[0] if field.endswith("elapsed_ms")
        },
    }
    if method.startswith("terra_"):
        metrics["resources"] = {
            "calls": sum(item["calls"] for item in results),
            "input_tokens": sum(item["input_tokens"] for item in results if item["input_tokens"] is not None),
            "output_tokens": sum(item["output_tokens"] for item in results if item["output_tokens"] is not None),
            "token_accounting_complete": all(
                item["input_tokens"] is not None and item["output_tokens"] is not None
                for item in results
            ),
        }
    return metrics


def _summarize_group(rows: list[dict]) -> dict:
    outcome = {
        (True, True): "both",
        (True, False): "calcite_only",
        (False, True): "terra_only",
        (False, False): "neither",
    }
    paired = Counter(dict.fromkeys(outcome.values(), 0))
    smaller = Counter(dict.fromkeys(("calcite", "terra", "tie"), 0))
    for row in rows:
        left, right = row["calcite"], row["terra_first"]
        paired[outcome[left["accepted"], right["accepted"]]] += 1
        if left["accepted"] and right["accepted"]:
            a, b = left["candidate_nodes"], right["candidate_nodes"]
            smaller["calcite" if a < b else "terra" if b < a else "tie"] += 1
    return {
        "scheduled_tasks": len(rows),
        "paired_outcomes": dict(paired),
        "smaller_among_shared_successes": dict(smaller),
        **{method: _summarize_method(rows, method)
           for method in ("calcite", "terra_first", "terra_final")},
    }


def summarize_comparison(report: dict) -> str:
    lines = [
        "# Calcite and Terra comparison",
        "",
        "Each repetition pairs one Calcite candidate per task with the archived Terra results.",
        "",
        "| Repeat | Method | Equivalent | Strict | Nodes removed | Total reduction | Mean reduction |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for group in report["repetitions"]:
        for method, label in (
            ("calcite", "Calcite"), ("terra_first", "Terra first"), ("terra_final", "Terra final"),
        ):
            metrics = group[method]
            scheduled = group["scheduled_tasks"]
            lines.append(
                f"| {group['repeat']} | {label} | "
                f"{metrics['equivalent']}/{scheduled} | {metrics['strict_simplification']}/{scheduled} | "
                f"{metrics['nodes_removed_total']} | {metrics['total_percent_reduction']:.2f}% | "
                f"{metrics['mean_percent_reduction']:.2f}% |"
            )
    lines.extend((
        "", "## Latency and resources", "",
        "| Repeat | Measurement | Timed tasks | Median ms | P95 ms | Calls | Input tokens | Output tokens |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ))
    for group in report["repetitions"]:
        for method, label, field in (
            ("calcite", "Calcite attempt", "attempt_elapsed_ms"),
            ("terra_first", "Terra attempt", "elapsed_ms"),
            ("calcite", "Calcite end to end", "elapsed_ms"),
            ("terra_final", "Terra end to end", "elapsed_ms"),
        ):
            metrics = group[method]
            latency = metrics["latency"][field]
            resource = metrics.get("resources", {})
            lines.append(
                f"| {group['repeat']} | {label} | {latency['observed']}/{latency['scheduled']} | "
                f"{_format_ms(latency['median_ms'])} | {_format_ms(latency['p95_ms'])} | "
                f"{resource.get('calls', '-')} | {resource.get('input_tokens', '-')} | "
                f"{resource.get('output_tokens', '-')} |"
            )
    if "provenance" in report:
        startup = report["provenance"]["jvm_startup_ms"]
        lines.extend(("", f"The Calcite JVM took {startup:.3f} ms to start before warm-up."))
    lines.extend(("", "The comparison JSON includes outcomes, per-family metrics and paired cases."))
    return "\n".join(lines) + "\n"


def _format_ms(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.3f}"
