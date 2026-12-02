"""Read-only reproduction of the archived development-pilot verification.

Run from the frozen execution directory. No model client, network request,
batch generation, environment-file loading, or evidence rewrite is permitted.
"""

import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import importlib.abc
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform


REFS = {
    "evaluation_commit": "4124a47e95cb8b9246fd345a648d9905b71d64aa",
    "runner_commit": "afb125d91bce30aafa12f6409aed0f1974665a90",
    "verifier_commit": "846e9f30ef596f9dcafa0d02b3a78748b386e5f4",
    "pilot_logs_commit": "dd54f5e643d908a9854b62c217a7029d661bfcd8",
    "pilot_config_commit": "58ec4a227b0fe46ca38933f350cd5d4b41d89c70",
}
VERSIONS = {"python": "3.13.7", "duckdb": "2.0.1", "sqlglot": "30.35.0", "z3-solver": "5.4.1.0"}
MANIFEST_PATH = "evaluation/team100/team100.jsonl"
MANIFEST_SHA256 = "dbdf74076486dd20d925631e0bd1143aa8352334d60e185d51152163801e28fd"
CONFIG_PATH = "evaluation/experiment_b/dev_pilot/config.json"
CONFIG_SOURCE_PATH = "LLM_pipeline/fixtures/team-dev-pilot-terra-v1.json"
CONFIG_SHA256 = "38fc2412e7bb42712321122951336abe18db9f12a1f270f6a644feb9c94f7da3"
A_PATH = "evaluation/team100/experiment_a_production.json"
A_SHA256 = "94dea3080a2729c4a0e5e00da9dbddc0007d27fa73a30955655ab0f63e46dc86"
CONFIG_ID = "team-dev-pilot-terra-v1"
LOG_PREFIX = "results/team-dev-pilot-terra-v1"
RAW_SHA256 = {
    "A2-01": "627ba2ee5f21c2d09f7ea036c96bddbf92a809fda18fb41758d293adfde7da26",
    "A2-02": "20cae16037d69c19e84d40d806fa20e519cd0290e3c89f350199bb8e1c9ccf6b",
    "A2-03": "c62b5ee7f611894cfbdb156c4f9ad6fbd48aabe2072a2398a1c5ac98814b89b6",
    "A2-04": "e265849b4f4ce35560cf03d6e05f7a19194f5ff6e4d1491f5c9f96443c5d5933",
    "B3-01": "1ff3acd64c3e504d56c4c9e21078e7fbf75d65b1ccf5f9a9ab177f09a17ee122",
    "B3-02": "599f1ab4c544f1865b4a524c373fc4f2bc84e4ae7008a56f74c97a250550479c",
    "B3-03": "20978fbeec6991b098e34b3c6ae362d99d20068f92e94995f61ee2f5f04385eb",
    "B3-04": "6343dce0a4444805a382652bdcf293633cd5a747379e156ff4a817de4ec7ff55",
    "C1-01": "a6597dcafee10bd889a5adcae0e362aebe2778d0c03b9d26e04dd8caa9bf733d",
    "C1-02": "2f76b060fd5db067e09b786df2b1ef82fe07c481df92eede1eef0d3e0d0e3b19",
    "C1-03": "0b3eb6ae111e0786834c094d67e2aac537cc672ab5ea73bec405bf3335b900c7",
    "C1-04": "19ba54c73c0f969cf1d1e3a760a9b6e63998856897b5b4c246f78e140e624052",
    "D1-01": "49bcd3381d4ba82266dcce5f56d7d941cbbc8863687db57e52fa37edcb10d57a",
    "D1-02": "8a7cee15b9af5825af90787efe096513dcd7ce895f0ef19ad6b54599a6df448a",
    "D1-03": "9875a4c001cbb248d4ee9e6065c9dfeb250820923f8332ec806774b38e5f3afd",
    "D1-04": "6b2e7e152ca0a50766e5c0ff7e9bf7fa7eccfd4be98cca2c16285af6a17c8df5",
    "E2-01": "2b2b7e60240b3bc589277792a6e65b9c4f870e8868aa8b79496038a00358b89d",
    "E2-02": "a6abb6234aa839963ee7c02d33527e3d40ca83c4248dddc77398f53628f892f9",
    "E2-03": "be7e46d3fdca70d30b6531eee4d74aa3c30c5a6352f5ecbe70689e230ac28e88",
    "E2-04": "ef02289e7ef959ba38f6bf59c29f6650ea178efcacea15732bb9e6249e7a2481",
}


def need(condition, message):
    if not condition:
        raise ValueError(message)


class NoModelImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"openai", "anthropic", "litellm", "dotenv", "LLM_pipeline"}:
            raise PermissionError("Model clients, pipeline execution and environment loaders are disabled")
        return None


def read_only_audit(event, arguments):
    if event.startswith("socket.") or event in {"subprocess.Popen", "os.system", "os.spawn", "os.posix_spawn"}:
        raise PermissionError("Network and child-process execution are disabled")
    if event in {"os.mkdir", "os.remove", "os.rmdir", "os.rename", "os.link", "os.symlink"}:
        raise PermissionError("Filesystem mutation is disabled")
    if event == "open":
        path, mode, flags = arguments
        if isinstance(path, (str, bytes, os.PathLike)):
            parts = Path(os.fsdecode(path)).parts
            if any(part.casefold().startswith(".env") for part in parts):
                raise PermissionError("Environment files are not read")
        write_flags = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
        if (isinstance(mode, str) and any(character in mode for character in "wax+")) or (isinstance(flags, int) and flags & write_flags):
            raise PermissionError("Files are opened read-only")


def raw(path):
    path = Path(path).resolve()
    need(not any(part.casefold().startswith(".env") for part in path.parts), "Environment files are not read")
    return path.read_bytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_data(data):
    def unique(items):
        result = {}
        for key, value in items:
            need(key not in result, "Duplicate JSON key: " + key)
            result[key] = value
        return result

    return json.loads(data, object_pairs_hook=unique)


def records(data):
    return [json_data(line) for line in data.splitlines() if line.strip()]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only local replay of 20 archived development-pilot candidates; no model/network calls")
    parser.add_argument("--evidence", type=Path, default=Path("evaluation/experiment_b/dev_pilot/verification.json"))
    parser.add_argument("--logs", type=Path, default=Path(LOG_PREFIX), help="Raw source-log directory; every original filename and SHA-256 remains mandatory")
    args = parser.parse_args(argv)
    sys.meta_path.insert(0, NoModelImports())
    sys.addaudithook(read_only_audit)
    try:
        root = Path.cwd().resolve()
        sys.path.insert(0, str(root))
        evidence = json_data(raw(args.evidence))
        need(evidence.get("status") == "VERIFIED_OFFLINE", "Existing published offline evidence is required")
        need(evidence.get("api_calls_this_round") == 0 and evidence.get("heldout_batch_executed") is False, "Evidence must describe offline rechecking, not new model execution")
        source = evidence["sources"]
        need(all(source.get(key) == value for key, value in REFS.items()), "Published evidence does not match the five fixed source commits")
        need(source.get("manifest_path") == MANIFEST_PATH and source.get("manifest_sha256") == MANIFEST_SHA256, "Manifest source identity differs")
        need(source.get("pilot_config_path") == CONFIG_SOURCE_PATH and source.get("pilot_config_sha256") == CONFIG_SHA256, "Config source identity differs")
        need(source.get("published_experiment_a_sha256") == A_SHA256, "Published Experiment A source hash differs")
        manifest_bytes, config_bytes, a_bytes = raw(root / MANIFEST_PATH), raw(root / CONFIG_PATH), raw(root / A_PATH)
        need(digest(manifest_bytes) == MANIFEST_SHA256, "Frozen manifest bytes differ")
        need(digest(config_bytes) == CONFIG_SHA256, "Frozen config bytes differ")
        need(digest(a_bytes) == A_SHA256, "Published Experiment A bytes differ; the report must not be rewritten")
        manifest_records = records(manifest_bytes)
        manifest = {task["task_id"]: task for task in manifest_records}
        need(len(manifest_records) == len(manifest) == 100, "Frozen manifest must contain 100 unique tasks")
        scheduled = {task_id for task_id, task in manifest.items() if task["split"] == "dev"}
        need(scheduled == set(RAW_SHA256), "The expected 20 development tasks differ")
        config, experiment_a = json_data(config_bytes), json_data(a_bytes)
        need(config["config_id"] == CONFIG_ID and config["run_kind"] == "model", "Archived model-config identity differs")
        need(config["benchmark_manifest"] == {"commit": REFS["evaluation_commit"], "path": MANIFEST_PATH, "sha256": MANIFEST_SHA256}, "Config does not identify the frozen manifest")
        need(config["code_revision"] == REFS["runner_commit"], "Runner revision differs")
        need(config["solver_timeout_ms"] == 5000, "Frozen solver timeout differs")
        versions = {"python": platform.python_version(), **{name: importlib.metadata.version(name) for name in ("duckdb", "sqlglot", "z3-solver")}}
        need(versions == VERSIONS, "Use the frozen offline Python/dependency versions: " + json.dumps(VERSIONS, sort_keys=True))
        need(experiment_a["dependency_versions"] == versions, "Current dependencies differ from published Experiment A")
        need(experiment_a.get("mode") == "production" and experiment_a.get("exit_code") == 0 and experiment_a.get("test_standin") is False, "Published Experiment A is not successful production evidence")
        from evaluation.production import load_production
        from evaluation.provenance import production_provenance
        from evaluation.scorer import score_logs

        api = load_production()
        provenance = production_provenance(api)
        need(provenance.get("verified") is True, "Current verifier is not source-backed production code")
        need(provenance == experiment_a["verifier_provenance"] == evidence["offline_recheck_environment"]["verifier_provenance"], "Current verifier bytes/exports differ from published Experiment A and the archived recheck")
        need(Path(api.__file__).resolve().is_relative_to(root / "verifier"), "Verifier imported outside the execution directory")
        old_results = evidence["tasks"]
        old_by_id = {item["task_id"]: item for item in old_results}
        need(len(old_results) == len(old_by_id) == 20 and set(old_by_id) == scheduled, "Published evidence needs one result for each development task")
        expected_names = {f"{CONFIG_ID}-{task_id}-r1.jsonl" for task_id in scheduled}
        need({path.name for path in args.logs.glob("*.jsonl")} == expected_names, "Raw log directory is missing logs or contains extra JSONL runs")
        validated_logs = {}
        for task_id in sorted(scheduled):
            filename = f"{CONFIG_ID}-{task_id}-r1.jsonl"
            expected_source = {"commit": REFS["pilot_logs_commit"], "path": f"{LOG_PREFIX}/{filename}", "records": 2, "sha256": RAW_SHA256[task_id]}
            need(old_by_id[task_id]["source_log"] == expected_source, task_id + ": published log source identity differs")
            validated_logs[task_id] = raw(args.logs / filename)
            need(digest(validated_logs[task_id]) == RAW_SHA256[task_id], task_id + ": raw source-log bytes differ")
        score = score_logs(root / MANIFEST_PATH, args.logs, config_paths=[root / CONFIG_PATH], split="dev", repeats=(1,), expected_tasks_per_repeat=20)
        need(score["integrity"]["complete"] is True and score["integrity"]["issues"] == [], "Saved log integrity is incomplete")
        original_nodes = candidate_nodes = calls = input_tokens = output_tokens = 0
        mismatches = []
        for task_id in sorted(scheduled):
            task, archived = manifest[task_id], old_by_id[task_id]
            filename = f"{CONFIG_ID}-{task_id}-r1.jsonl"
            data = validated_logs[task_id]
            source_log = archived["source_log"]
            need(source_log == {"commit": REFS["pilot_logs_commit"], "path": f"{LOG_PREFIX}/{filename}", "records": 2, "sha256": RAW_SHA256[task_id]}, task_id + ": published log source identity differs")
            need(digest(data) == RAW_SHA256[task_id], task_id + ": raw source-log bytes differ")
            saved = records(data)
            need(len(saved) == 2, task_id + ": expected exactly an attempt and terminal record")
            attempts = [record for record in saved if record["record_type"] == "attempt"]
            ends = [record for record in saved if record["record_type"] == "run_end"]
            need(len(attempts) == len(ends) == 1 and attempts[0]["attempt_no"] == 1, task_id + ": first-attempt identity differs")
            attempt, end = attempts[0], ends[0]
            need(archived["run_id"] == attempt["run_id"] == end["run_id"], task_id + ": archived run identity differs")
            need(archived["candidate_sql"] == attempt["candidate_sql"] == end["selected_sql"], task_id + ": archived candidate SQL differs")
            need(archived["preflight_matches_saved"] is True and archived["verification_matches_saved"] is True and archived["strictly_smaller"] is True, task_id + ": archived comparison flags differ")
            preflight = api.validate_input(task["schema_sql"], task["original_sql"], timeout_ms=5000)
            checked = api.verify(task["schema_sql"], task["original_sql"], attempt["candidate_sql"], timeout_ms=5000)
            if preflight != end["preflight_result"] or preflight != archived["preflight"]:
                mismatches.append(task_id + ": current validate_input differs from the saved run or published recheck")
            if checked != attempt["check_result"] or checked != archived["verification"]:
                mismatches.append(task_id + ": current verify differs from the saved run or published recheck")
            if preflight.get("status") != "READY" or checked.get("status") != "EQUIVALENT" or not checked["candidate_nodes"] < checked["original_nodes"]:
                mismatches.append(task_id + ": current verdict is not READY/EQUIVALENT with strict reduction")
            for field, key in (("historical_calls", "calls_used"), ("historical_input_tokens", "input_tokens"), ("historical_output_tokens", "output_tokens")):
                need(archived[field] == end[key], task_id + ": historical resources differ")
            original_nodes += checked["original_nodes"]
            candidate_nodes += checked["candidate_nodes"]
            calls += end["calls_used"]
            input_tokens += end["input_tokens"]
            output_tokens += end["output_tokens"]
        need(not mismatches, "; ".join(mismatches))
        measured = evidence["measurements"]
        expected_measurements = {"runs": 20, "preflight_matches": 20, "verification_matches": 20,
                                 "original_nodes_total": original_nodes, "candidate_nodes_total": candidate_nodes,
                                 "nodes_removed": original_nodes - candidate_nodes, "historical_calls": calls,
                                 "historical_input_tokens": input_tokens, "historical_output_tokens": output_tokens}
        need(all(measured.get(key) == value for key, value in expected_measurements.items()), "Recomputed measurements differ from the published evidence")
        reduction = 100 * (original_nodes - candidate_nodes) / original_nodes
        need(math.isclose(measured["aggregate_percent_reduction"], reduction, rel_tol=0, abs_tol=1e-12), "Aggregate reduction differs")
        need(all(group[name]["numerator"] == group[name]["denominator"] == 20 for group in score["repetitions"] for name in ("first_equivalence", "first_simplification", "final_simplification")), "Scored success counts differ")
        print(f"PASS: 20/20 current production preflight and verification results exactly match both archived records; nodes {original_nodes}->{candidate_nodes}.")
        print(f"PASS: fixed input hashes and published Experiment A provenance match; historical calls={calls}, input/output tokens={input_tokens}/{output_tokens}.")
        print("READ-ONLY: model/network calls this invocation=0; no evidence rewritten. Historical live DuckDB/verifier source remain UNCONFIRMED; exact live prompt text remains NOT_ARCHIVED.")
        return 0
    except Exception as error:
        print(f"FAIL: {type(error).__name__}: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
