"""Entry point for running the offline rule-based comparison."""

import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path
from platform import python_version
from time import perf_counter

import verifier

from .adapter import CalciteAdapter, CalciteAdapterError
from .comparison import compare_with_terra, summarize_comparison
from .runner import CalciteRun, run_calcite_case


_ROOT = Path(__file__).resolve().parent
_ARCHIVE = "4622353c7df9e099d20ea1a3943ba3fdc94a6153"
_DEFAULT_LIB = _ROOT / "java/build/install/calcite-baseline/lib"


def main() -> int:
    """Manage the worker and write the baseline and comparison reports."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("evaluation/team100/team100.jsonl"))
    parser.add_argument("--worker-lib", type=Path, default=_DEFAULT_LIB,
                        help="The lib directory produced by Gradle installDist")
    parser.add_argument("--split", choices=("dev", "test"), default="test")
    parser.add_argument("--terra-logs", type=Path, default=Path("results/team-test-terra-v1"))
    parser.add_argument("--terra-config", type=Path,
                        default=Path("evaluation/experiment_b/heldout/team-test-terra-v1.json"))
    parser.add_argument("--terra-score", type=Path,
                        default=Path("evaluation/experiment_b/formal_run/score.json"))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    try:
        _run(args)
    except (OSError, ValueError, CalciteAdapterError) as error:
        parser.exit(2, f"Calcite baseline failed: {error}\n")
    return 0


def _run(args: argparse.Namespace) -> None:
    config = json.loads(args.terra_config.read_bytes())
    manifest = args.manifest.read_bytes()
    if config["config_id"] != "team-test-terra-v1" or config["solver_timeout_ms"] != 5000:
        raise ValueError("Use the frozen Experiment B Terra config.")
    if hashlib.sha256(manifest).hexdigest() != config["benchmark_manifest"]["sha256"]:
        raise ValueError("The manifest hash differs from the frozen Terra config.")
    tasks = [json.loads(line) for line in manifest.splitlines() if line.strip()]
    dev = [task for task in tasks if task["split"] == "dev"]
    test = [task for task in tasks if task["split"] == "test"]
    if len(tasks) != 100 or len(dev) != 20 or len(test) != 80 or len({task["task_id"] for task in tasks}) != 100:
        raise ValueError("The frozen manifest must have 20 dev and 80 test tasks with unique IDs.")

    versions = {package: version(package) for package in ("duckdb", "sqlglot", "z3-solver")}
    if any(config["dependency_versions"][package] != value for package, value in versions.items()):
        raise ValueError("Install the pinned DuckDB, SQLGlot and z3-solver versions before running.")

    test_mode = args.split == "test"
    if test_mode:
        _check_verifier_provenance(config)
    output = args.output_dir
    names = ["calcite_results.jsonl"]
    if test_mode:
        names.extend(("comparison.json", "comparison.md"))
    for name in names:
        if (output / name).exists():
            raise ValueError(f"Choose an output directory without an existing {name}.")

    jars = sorted(args.worker_lib.glob("*.jar"))
    if not jars:
        raise ValueError(f"Build the Calcite worker with Gradle installDist. No JARs at {args.worker_lib}.")
    command = ["java", "-cp", str(args.worker_lib.resolve() / "*"), "sqlsimplifier.calcite.CalciteWorker"]
    timeout_ms = config["solver_timeout_ms"]
    adapter = CalciteAdapter()
    try:
        start = perf_counter()
        adapter.start(command)
        startup_ms = (perf_counter() - start) * 1000
        development = _warm_up(dev, adapter, timeout_ms=timeout_ms)
        print(f"Round-trip checks passed on {len(development)} development tasks.")
        if test_mode:
            # Hash the adapter and worker before generating held-out candidates.
            provenance = _provenance(adapter, jars, startup_ms, versions, config)
            results = [run_calcite_case(task, adapter, timeout_ms=timeout_ms) for task in test]
        else:
            results = development
    finally:
        adapter.close()

    report = None
    if test_mode:
        report = compare_with_terra(
            results, manifest=args.manifest, terra_logs=args.terra_logs,
            terra_config=args.terra_config, terra_score=args.terra_score,
        )
        report["provenance"] = provenance
    output.mkdir(parents=True, exist_ok=True)
    with (output / "calcite_results.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for case in results:
            stream.write(json.dumps(case, allow_nan=False) + "\n")
    if report is not None:
        with (output / "comparison.json").open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write("\n")
        with (output / "comparison.md").open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(summarize_comparison(report))
    print(f"Wrote {len(results)} Calcite results to {output}.")


def _warm_up(tasks: list[dict], adapter: CalciteAdapter, *, timeout_ms: int) -> list[CalciteRun]:
    results = []
    for task in tasks:
        schema, original = task["schema_sql"], task["original_sql"]
        # Check the bridge by itself, then exercise the simplification path
        # in the same JVM before any held-out time is measured.
        candidate = adapter.round_trip(schema, original)
        checked = verifier.verify(schema, original, candidate, timeout_ms=timeout_ms)
        if checked["status"] != "EQUIVALENT" or checked["original_nodes"] != checked["candidate_nodes"]:
            raise ValueError(f"SQL/Rex round trip failed on {task['task_id']}: {checked}")
        results.append(run_calcite_case(task, adapter, timeout_ms=timeout_ms))
    return results


def _check_verifier_provenance(config: dict) -> None:
    try:
        from evaluation.provenance import production_provenance
    except ModuleNotFoundError as error:
        raise ValueError("Use the integrated checkout with Martin's archived evaluation package.") from error
    actual = production_provenance(verifier)
    if not actual["verified"] or actual["fingerprint"] != config["verifier_provenance"]["fingerprint"]:
        raise ValueError(f"Load the exact verifier sources pinned at {config['verifier_revision']}.")


def _provenance(
    adapter: CalciteAdapter, jars: list[Path], startup_ms: float, versions: dict, config: dict
) -> dict:
    java = _ROOT / "java"
    files = sorted([
        *_ROOT.glob("*.py"), *java.glob("*.gradle"), java / "gradle.lockfile",
        *(java / "src").rglob("*.java"),
    ])
    return {
        "archive_commit": _ARCHIVE,
        "config_id": config["config_id"],
        "verifier_revision": config["verifier_revision"],
        "verifier_fingerprint": config["verifier_provenance"]["fingerprint"],
        "timeout_ms": config["solver_timeout_ms"],
        "python_version": python_version(),
        "dependency_versions": versions,
        **adapter.runtime,
        "jvm_startup_ms": startup_ms,
        "adapter_source_sha256": {
            path.relative_to(_ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in files
        },
        "worker_jars_sha256": {jar.name: hashlib.sha256(jar.read_bytes()).hexdigest() for jar in jars},
        "model_api_calls": 0,
    }


if __name__ == "__main__":
    raise SystemExit(main())
