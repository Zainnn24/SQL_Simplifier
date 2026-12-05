"""Replay the frozen Experiment B candidates offline; never call a model."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
MANIFEST_SHA256 = "dbdf74076486dd20d925631e0bd1143aa8352334d60e185d51152163801e28fd"
A_SHA256 = "94dea3080a2729c4a0e5e00da9dbddc0007d27fa73a30955655ab0f63e46dc86"
FINGERPRINT = "7e14037aaa1fb80696e9c89f66a9ece287ce60852406bf6e911b187e5d32cf9b"
VERSIONS = {"python": "3.13.7", "duckdb": "2.0.1", "sqlglot": "30.35.0", "z3-solver": "5.4.1.0"}
CONFIG_ID = "team-test-terra-v1"
TIMEOUT_MS = 5000


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def nonfinite(value):
        raise ValueError("Non-finite JSON number")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install_guards(output):
    """Block credential files, model imports, network, subprocesses and other writes."""
    class NoModelImports:
        def find_spec(self, fullname, path=None, target=None):
            if fullname.split(".")[0] in {"openai", "dotenv", "LLM_pipeline", "httpx", "requests"}:
                raise RuntimeError("Model/client imports are forbidden during offline replay")
            return None
    sys.meta_path.insert(0, NoModelImports())

    def audit(event, args):
        if event in {"socket.connect", "socket.connect_ex", "socket.getaddrinfo", "socket.bind", "socket.sendto", "subprocess.Popen", "os.system"}:
            raise RuntimeError("Network and subprocess access are forbidden during offline replay")
        if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            if path.name.casefold() == ".env":
                raise RuntimeError("Credential file access is forbidden during offline replay")
            mode, flags = args[1], args[2]
            writing = (isinstance(mode, str) and any(char in mode for char in "wax+")) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            if writing and path != output:
                raise RuntimeError("Only the selected replay report may be written")
        if event in {"os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.truncate", "os.link", "os.symlink"}:
            raise RuntimeError("Filesystem mutations other than the selected report are forbidden")
    sys.addaudithook(audit)


def replay(root, manifest, logs):
    issues, results, invalid_cases, preflights = [], [], [], []
    report = {"format_version": "experiment-b-candidate-replay-v1", "mode": "offline_real_verifier",
              "model_calls_this_round": 0, "network_access": "BLOCKED", "timeout_ms": TIMEOUT_MS,
              "issues": issues, "preflights": preflights, "attempts": results, "invalid_candidate_cases": invalid_cases}

    def issue(code, message, **identity):
        issues.append({"code": code, "message": message, **identity})

    def require(condition, code, message, **identity):
        if not condition:
            issue(code, message, **identity)
        return condition

    def label(path):
        return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()

    versions = {"python": platform.python_version(), **{name: importlib.metadata.version(name) for name in VERSIONS if name != "python"}}
    report["dependency_versions"] = versions
    if not require(versions == VERSIONS, "DEPENDENCY_MISMATCH", "Python or verifier dependency versions differ from the frozen versions"):
        return report
    evidence = root / "evaluation/team100/experiment_a_production.json"
    if not require(sha256(evidence) == A_SHA256, "EVIDENCE_MISMATCH", "Published Experiment A bytes differ from the frozen evidence"):
        return report
    published = strict_json(evidence.read_bytes())
    sys.path.insert(0, str(root))
    import verifier
    from evaluation.provenance import production_provenance
    actual_provenance = production_provenance(verifier)
    report["verifier_provenance"] = actual_provenance
    if not require(Path(verifier.__file__).resolve() == root / "verifier/__init__.py" and actual_provenance.get("verified") is True
                   and actual_provenance.get("fingerprint") == FINGERPRINT and actual_provenance == published["verifier_provenance"],
                   "PROVENANCE_MISMATCH", "The actual production verifier does not exactly match published Experiment A"):
        return report
    if not require(sha256(manifest) == MANIFEST_SHA256, "MANIFEST_MISMATCH", "Canonical manifest bytes differ from the frozen input"):
        return report
    tasks = [strict_json(line) for line in manifest.read_bytes().splitlines() if line.strip()]
    selected = {task["task_id"]: task for task in tasks if task["split"] == "test"}
    require(len(tasks) == 100 and len(selected) == 80, "POPULATION_MISMATCH", "Expected 100 canonical tasks and 80 unique test tasks")
    scheduled = {f"{CONFIG_ID}-{task_id}-r{repeat}": (task_id, repeat) for task_id in selected for repeat in (1, 2, 3)}
    files = sorted(logs.glob("*.jsonl"))
    require(len(files) == 240 and {path.stem for path in files} == set(scheduled), "SCHEDULE_MISMATCH", "Logs must contain exactly the 240 scheduled run files")
    report["inputs"] = {"manifest": {"path": label(manifest), "sha256": sha256(manifest)},
                        "experiment_a": {"path": label(evidence), "sha256": sha256(evidence)},
                        "logs": [{"path": label(path), "sha256": sha256(path)} for path in files]}
    ready = {}
    for task_id, task in sorted(selected.items()):
        actual = verifier.validate_input(task["schema_sql"], task["original_sql"], timeout_ms=TIMEOUT_MS)
        ready[task_id] = actual
        preflights.append({"task_id": task_id, "actual": actual})
        require(actual["status"] == "READY", "PREFLIGHT_MISMATCH", "Source task is not READY", task_id=task_id, actual=actual)
    expected_counts, actual_counts = Counter(), Counter()
    terminal_runs = 0
    for path in files:
        records = [strict_json(line) for line in path.read_bytes().splitlines() if line.strip()]
        run_id = path.stem
        if run_id not in scheduled:
            issue("UNSCHEDULED_RUN", "Run filename is outside the planned population", run_id=run_id)
            continue
        task_id, repeat = scheduled[run_id]
        identity = {"run_id": run_id, "task_id": task_id, "repeat": repeat}
        task = selected[task_id]
        require(all(record.get("run_id") == run_id and record.get("task_id") == task_id and record.get("repeat") == repeat
                    and record.get("split") == "test" and record.get("config_id") == CONFIG_ID for record in records),
                "IDENTITY_MISMATCH", "Log record identity differs from its scheduled run", **identity)
        attempts = sorted((record for record in records if record.get("record_type") == "attempt"), key=lambda record: record["attempt_no"])
        ends = [record for record in records if record.get("record_type") == "run_end"]
        require([attempt["attempt_no"] for attempt in attempts] == list(range(1, len(attempts) + 1)) and 1 <= len(attempts) <= 4,
                "ATTEMPT_SEQUENCE_MISMATCH", "Attempts must be consecutive and within the four-call cap", **identity)
        require(len(ends) == 1, "RUN_END_MISMATCH", "Expected exactly one run_end", **identity)
        end = ends[0] if len(ends) == 1 else {}
        require(end.get("preflight_result") == ready[task_id], "LOGGED_PREFLIGHT_MISMATCH", "Logged preflight differs from actual READY result", **identity)
        require(end.get("calls_used") == len(attempts), "CALL_COUNT_MISMATCH", "Terminal call count differs from recorded attempts", **identity)
        run_results = {}
        for attempt in attempts:
            attempt_identity = {**identity, "attempt_no": attempt["attempt_no"]}
            if not require(attempt.get("outcome") == "CHECKED" and isinstance(attempt.get("candidate_sql"), str),
                           "ATTEMPT_OUTCOME_MISMATCH", "Every archived attempt must contain a CHECKED SQL candidate", **attempt_identity):
                continue
            expected = attempt["check_result"]
            actual = verifier.verify(task["schema_sql"], task["original_sql"], attempt["candidate_sql"], timeout_ms=TIMEOUT_MS)
            expected_counts[expected["status"]] += 1
            actual_counts[actual["status"]] += 1
            differences = {key: {"expected": expected.get(key), "actual": actual.get(key)}
                           for key in ("status", "original_nodes", "candidate_nodes", "diagnostic")
                           if type(expected.get(key)) is not type(actual.get(key)) or expected.get(key) != actual.get(key)}
            matched = not differences
            results.append({**attempt_identity, "expected": expected,
                            "actual": actual, "matches": matched, "differences": differences})
            run_results[attempt["attempt_no"]] = actual
            if not matched:
                issue("VERIFIER_RESULT_MISMATCH", "Actual candidate result differs from the logged contract", **attempt_identity, differences=differences)
        last = attempts[-1] if attempts else {}
        final = run_results.get(last.get("attempt_no"), {})
        accepted = (end.get("terminal_reason") == "ACCEPTED" and end.get("accepted") is True
                    and end.get("selected_sql") == last.get("candidate_sql") and final.get("status") == "EQUIVALENT"
                    and type(final.get("candidate_nodes")) is int and type(final.get("original_nodes")) is int
                    and final["candidate_nodes"] < final["original_nodes"])
        terminal_runs += int(accepted)
        require(accepted, "ACCEPTANCE_MISMATCH", "Final selection must be the last actually equivalent and strictly smaller candidate", **identity)
        for attempt in attempts:
            if attempt.get("check_result", {}).get("status") == "INVALID_CANDIDATE":
                first = run_results.get(attempt["attempt_no"], {})
                second = next((item for item in attempts if item["attempt_no"] == attempt["attempt_no"] + 1), {})
                followed = attempt["attempt_no"] == 1 and second.get("attempt_no") == 2 and second == last and accepted
                require(followed and first.get("status") == "INVALID_CANDIDATE", "INVALID_RETRY_MISMATCH", "Invalid first candidate must be followed by an accepted second candidate", **identity)
                invalid_cases.append({**identity, "original_sql": task["original_sql"], "first_candidate_sql": attempt["candidate_sql"],
                                      "logged_diagnostic": attempt["check_result"].get("diagnostic"), "actual_diagnostic": first.get("diagnostic"),
                                      "diagnostics_match": attempt["check_result"].get("diagnostic") == first.get("diagnostic"),
                                      "accepted_second_candidate_sql": second.get("candidate_sql"), "accepted_second_candidate_confirmed": followed})
    require(expected_counts == actual_counts == {"EQUIVALENT": 240, "INVALID_CANDIDATE": 7}, "STATUS_COUNTS_MISMATCH",
            "Expected exactly 247 replayed candidates: 240 EQUIVALENT and seven INVALID_CANDIDATE", expected=dict(expected_counts), actual=dict(actual_counts))
    require(len(results) == 247 and len(invalid_cases) == 7 and terminal_runs == 240, "TOTALS_MISMATCH", "Expected 247 checks, seven invalid retry cases and 240 confirmed terminal acceptances")
    report["summary"] = {"scheduled_runs": 240, "run_files": len(files), "unique_test_tasks": len(selected), "preflight_checks": len(preflights),
                         "checked_attempts": len(results), "expected_status_counts": dict(expected_counts), "actual_status_counts": dict(actual_counts),
                         "matched_attempts": sum(result["matches"] for result in results), "invalid_candidate_cases": len(invalid_cases), "confirmed_accepted_runs": terminal_runs}
    return report


def main(argv=None):
    root = Path.cwd().resolve()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=root / "evaluation/team100/team100.jsonl", help="Frozen canonical benchmark JSONL (default: current project root)")
    parser.add_argument("--logs", type=Path, default=root / "results/team-test-terra-v1", help="Read-only copied 240-run log directory")
    parser.add_argument("--output", type=Path, default=root / "evaluation/experiment_b/formal_run/verification.json", help="Only permitted output file; parent directory must already exist")
    args = parser.parse_args(argv)
    manifest, logs, output = (path.resolve() for path in (args.manifest, args.logs, args.output))
    protected = {manifest, root / "evaluation/team100/experiment_a_production.json",
                 root / "evaluation/experiment_b/heldout/team-test-terra-v1.json", root / "evaluation/experiment_b/dev_pilot/config.json"}
    if output.suffix.lower() != ".json" or output.is_relative_to(logs) or not output.parent.is_dir() or output in protected:
        parser.error("Output must be a separate JSON report outside the logs, manifest and published evidence; its parent must exist")
    install_guards(output)
    try:
        report = replay(root, manifest, logs)
    except Exception as error:
        report = {"format_version": "experiment-b-candidate-replay-v1", "mode": "offline_real_verifier", "model_calls_this_round": 0,
                  "issues": [{"code": "REPLAY_ERROR", "message": f"{type(error).__name__}: {error}"}]}
    report["complete"] = not report["issues"]
    report["exit_code"] = 0 if report["complete"] else 1
    output.write_bytes((json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8"))
    print(json.dumps({"complete": report["complete"], "issues": len(report["issues"]), "summary": report.get("summary")}, sort_keys=True))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
