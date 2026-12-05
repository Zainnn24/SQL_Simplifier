"""Check the frozen held-out plan locally without credentials or model calls."""

import argparse
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import platform
import re
import sys
from pathlib import Path


CONFIG_ID = "team-test-terra-v1"
EVALUATION_REVISION = "4124a47e95cb8b9246fd345a648d9905b71d64aa"
RUNNER_REVISION = "afb125d91bce30aafa12f6409aed0f1974665a90"
VERIFIER_REVISION = "846e9f30ef596f9dcafa0d02b3a78748b386e5f4"
MANIFEST_PATH = "evaluation/team100/team100.jsonl"
MANIFEST_SHA256 = "dbdf74076486dd20d925631e0bd1143aa8352334d60e185d51152163801e28fd"
EXPERIMENT_A_PATH = "evaluation/team100/experiment_a_production.json"
EXPERIMENT_A_SHA256 = "94dea3080a2729c4a0e5e00da9dbddc0007d27fa73a30955655ab0f63e46dc86"
VERIFIER_FINGERPRINT = "7e14037aaa1fb80696e9c89f66a9ece287ce60852406bf6e911b187e5d32cf9b"
PILOT_PATH = "evaluation/experiment_b/dev_pilot/config.json"
PILOT_SHA256 = "38fc2412e7bb42712321122951336abe18db9f12a1f270f6a644feb9c94f7da3"
OUTPUT_DIRECTORY = "results/team-test-terra-v1"
EXECUTION_ROOT = Path(r"C:\Users\Martin\Desktop\ECE 1724 Verification\execution\team-test-terra-v1")
VERSIONS = {"python": "3.13.7", "openai": "2.8.0", "python-dotenv": "0.21.0",
            "sqlglot": "30.35.0", "z3-solver": "5.4.1.0", "duckdb": "2.0.1"}
PLAN = {"split": "test", "repeats": [1, 2, 3], "tasks_per_repeat": 80,
        "runs": 240, "dev_runs": 0, "max_model_requests": 960}
POLICY = {"run_kind": "model", "model_id": "gpt-6.1-terra",
          "sampling": {"reasoning": {"effort": "none"}, "max_output_tokens": 256},
          "prompt_version": "generic-v1", "output_parser": "sql-or-single-fence-v1",
          "solver_timeout_ms": 5000, "model_timeout_s": 60,
          "max_model_calls": 4, "transport_policy": "no_automatic_retry"}
PINNED_SOURCE_SHA256 = {'runner': {'LLM_pipeline/__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
            'LLM_pipeline/__main__.py': '28d691dd7ec70ce85a7e110e2496d8b167eaee88f6e048dce4a5cd093fbc53b7',
            'LLM_pipeline/config.py': '97350d720c5401f2c87484be2e19db1c11eb495e48a399561436fecaa0f6740d',
            'LLM_pipeline/e2_fixture.py': 'b67836d6eff151a1ed52fb4a52f94be142ffcd5b76d49054869a242bce50761c',
            'LLM_pipeline/journal.py': '968f6e7f620d4ca8ae86470cffa3ec9772bf696ab89ea2e8aecd7478bacb2d9a',
            'LLM_pipeline/logs.py': '6b8a93bd4030f85e622ddcedff6ff987f189eb09e14a04adf34025d8dd79d268',
            'LLM_pipeline/model.py': '8138c9c992a2fb40e2ab06a108e16637591c32356e900b56180a5af9df3e9d72',
            'LLM_pipeline/prompt.py': '9e487d69e85ce7d62f1872e90a5319257409de1620876f996fbf5211cbca6e13',
            'LLM_pipeline/prompts/generic-v1.txt': '49d4e5c3ab3cfbebf310f5d46ab6042f125bd3dab48eb835ca2672c0ed3c617f',
            'LLM_pipeline/runner.py': 'd38b466116832a9f43f2ac0b5466ede0ae20c04640d09fb3246ea862fedcee75',
            'LLM_pipeline/tests/test_batch.py': '3dbf2f6416dcc6e15ed8890f61f44a82d789a897138dc9831762a1a734000766',
            'LLM_pipeline/tests/test_recovery.py': 'fd58a433e9c8129bdc83bf3be0936c73004fcd1de7f1adc10b5da4840c7d91fe',
            'LLM_pipeline/tests/test_repair.py': '3aeb3d398f175440b324e5df4dfd204a5bacca8e16f6f213ebc438f0ccf3cf88',
            'LLM_pipeline/tests/test_scripted_e2.py': '5f490fd65dc3eeb80f1c5abca61b3b751b8eccb15a6f62e4b24c9a49fdc2a2b1'},
 'evaluation': {'evaluation/__init__.py': '194013e93c2d2e69ca92dcee0f3190a78b0a782ee0957943439a737b6189f567',
                'evaluation/__main__.py': 'eb81a1ff97684ee5ee9ec4259e948669436be0c9ae4d63f786ef3b67143d3841',
                'evaluation/author_checks.py': '01f1f2d3989a21637c69eafc802b80273a596b6af3db87e55e1eb86fe3886486',
                'evaluation/benchmark_check.py': '9cf550c2ac180156c968bd46f51df60c3190eb17015659364ead99838f6e817b',
                'evaluation/cli.py': '63b740d67465639a9beb5b29650fad9098fac13c3b605d49403b1cc8b22f6e5c',
                'evaluation/duckdb_oracle.py': '5f1dc81300e532d967c845e0bd893344771953951a0a8590aebbee33a4c80e9a',
                'evaluation/production.py': 'e881462e69bab2771bc7331cbd06ae4d1f1116bc20ffc6a8f6f16e52ad1b4156',
                'evaluation/provenance.py': 'a67a9cec5466b36e1549600169d31d47eb8c5972f18df95f1682bfff404625af',
                'evaluation/row_evaluator.py': 'a3f88cfea439d1be58a72cc4ce6c68d840c5042931fea905178b9032a78b53a6',
                'evaluation/sample_check.py': '657fedcc844de6c37b01514dd1412be790af469d4b5bc795baf777a12879d9c9',
                'evaluation/scorer.py': '61b9b08f8717f3f1a6a58744acbda20343059d60024bc5f5a3ec0c5e50b9d283',
                'evaluation/tests/__init__.py': '49fca9347400f2358a5c29d721f33d5b9c2a350567644800735a73127d341541',
                'evaluation/tests/test_benchmark_check.py': 'c9d8daf690713eb3fe90ec0d19f1131ee2b8543b0c357338c758764b42734bad',
                'evaluation/tests/test_benchmark_evidence.py': '6571a0a28c317c694b7a162df17255136ae52922e44969eaf197b1aa4ca84229',
                'evaluation/tests/test_development_families.py': 'd5a65abefceb63f4d1d75204d9d44723122dc400e76d0fac0a8cb638ddb35b16',
                'evaluation/tests/test_duckdb_oracle.py': 'dca0b1e9008d2ecec4fb0f618c95fd68d221214f3109ce903228c7342a9acbdd',
                'evaluation/tests/test_personal_benchmark.py': 'd90b55c3956b053d08bab3e85a6a55a294b7a825e03a2436ffff49ad14c89d2c',
                'evaluation/tests/test_provenance.py': 'f0b4d98344a4a071751dc6ca991106fee68d928644fb2e745df2b72f5a79c08e',
                'evaluation/tests/test_reproduction_hashes.py': '3fe5630785940e2e882d3d71115c8920f1766b26b326b26f063a4b9ea62d06b8',
                'evaluation/tests/test_row_evaluator.py': 'f0b77445c3238a13de2f2152c796142fd1fb58bdcf562a3ac6f9281964147a4b',
                'evaluation/tests/test_sample_check.py': '65c86a6ade07a712fe46bdcdb74bfa4d68e99aa229740ae30a17aadd70556742',
                'evaluation/tests/test_scorer.py': 'b3db7c301f937253332f9dee829fb2c25ab0451c024a999c316f23f0718db5ac',
                'evaluation/tests/test_scorer_closeout.py': '24f19b7b532c6142288acf80e90e2c376c5e2403b1e645de564e3b3c9c0bebfa',
                'evaluation/tests/test_scorer_edge_cases.py': '9554f0ab936ed7e47ef2dc9aec752e3976ad6721d652d6c81334fd54dc2f1e30',
                'evaluation/tests/test_verifier_check.py': 'fe47c3cfac12cbd7b60dfad5a3649abcbb9e84fa8d9a0effd7cf7969c48331cf',
                'evaluation/tests/test_verifier_fixture_records.py': '1da47589e1387720946d55cc200a39786d5bf6f28b5a7cf7195b3d8ecdac4dfb',
                'evaluation/tests/test_verifier_probes.py': 'b9967a1bf44d08f08f80dd88278c6e666c4f7ee0b20a6f596ef7c40bce30ec35',
                'evaluation/verifier_check.py': '6d248a9b0b094692d0ac00e5dfe2c3e7b58af9a5320e1124e687b6cd8689225f',
                'evaluation/verifier_probes.py': '7c78bf162bc92905c830d47dcd99daaba5e4d0c9522954f3327237140f706fb0'},
 'verifier': {'verifier/__init__.py': 'c2c92ec97a343965ca172c380d40ba0509621d2b5a03e9a201473ba76ff36d5a',
              'verifier/__main__.py': '6810f721619af883b67147d665f8ab64f2458b373e07a961f91acf048a8e80cb',
              'verifier/_replay.py': '2c6eeb33f9ea040c679e4917daeb5058372a36e8d4e97ad99b15970743b382cb',
              'verifier/checking.py': 'bdd0f3629aa4fe7729e95c3c9c5d4d7dd9b9080319968e79abb1c5f9bfc69710',
              'verifier/contracts.py': 'b92ab2d7dfbdefe0ca2d0613dd676fc99e9aa51a20af1bfb1224d47b21aa2a60',
              'verifier/encoding.py': '46b6ebd398b03e897e57725b9b1e9febc4ee2284547c96a2a4b8b4e3af5bb522',
              'verifier/tests/__init__.py': 'fea69b13da2805995ddae00a151a2471247d381d1d91d05ca50fa9e7bcac6bd2',
              'verifier/tests/test_checking.py': 'e9aed68ae5948d4d1832e2acb9fb3d8d720bb12188df7f826f98380ce302d272',
              'verifier/tests/test_cli.py': 'eca99a377f0b75eb51f1808a8201678004d91e6873981f706ee6c703e64314b1',
              'verifier/tests/test_schema.py': 'aab584fe29eebe3ab9d872bef646b8ff3b098d103b8e63ab7651c7b3276583ff',
              'verifier/tests/test_select.py': '698b4905abf6f651a1632676bd7d177980a959a759fe7b072df6a73f95fb8e2a',
              'verifier/tests/test_verify.py': '42ec421fd849bb33b22ac3e0372d876b6f258d800c5040fd206fecdc03b0f0de'}}
EXPECTED_VERIFIER_PROVENANCE = {'diagnostic': None,
 'exports': {'InputError': {'file': 'verifier/contracts.py',
                            'module': 'verifier.contracts',
                            'qualname': 'InputError'},
             'encode_query': {'file': 'verifier/encoding.py',
                              'module': 'verifier.encoding',
                              'qualname': 'encode_query'},
             'validate_input': {'file': 'verifier/checking.py',
                                'module': 'verifier.checking',
                                'qualname': 'validate_input'},
             'verify': {'file': 'verifier/checking.py', 'module': 'verifier.checking', 'qualname': 'verify'}},
 'files': {'verifier/__init__.py': 'c2c92ec97a343965ca172c380d40ba0509621d2b5a03e9a201473ba76ff36d5a',
           'verifier/__main__.py': '6810f721619af883b67147d665f8ab64f2458b373e07a961f91acf048a8e80cb',
           'verifier/_replay.py': '2c6eeb33f9ea040c679e4917daeb5058372a36e8d4e97ad99b15970743b382cb',
           'verifier/checking.py': 'bdd0f3629aa4fe7729e95c3c9c5d4d7dd9b9080319968e79abb1c5f9bfc69710',
           'verifier/contracts.py': 'b92ab2d7dfbdefe0ca2d0613dd676fc99e9aa51a20af1bfb1224d47b21aa2a60',
           'verifier/encoding.py': '46b6ebd398b03e897e57725b9b1e9febc4ee2284547c96a2a4b8b4e3af5bb522',
           'verifier/tests/__init__.py': 'fea69b13da2805995ddae00a151a2471247d381d1d91d05ca50fa9e7bcac6bd2',
           'verifier/tests/test_checking.py': 'e9aed68ae5948d4d1832e2acb9fb3d8d720bb12188df7f826f98380ce302d272',
           'verifier/tests/test_cli.py': 'eca99a377f0b75eb51f1808a8201678004d91e6873981f706ee6c703e64314b1',
           'verifier/tests/test_schema.py': 'aab584fe29eebe3ab9d872bef646b8ff3b098d103b8e63ab7651c7b3276583ff',
           'verifier/tests/test_select.py': '698b4905abf6f651a1632676bd7d177980a959a759fe7b072df6a73f95fb8e2a',
           'verifier/tests/test_verify.py': '42ec421fd849bb33b22ac3e0372d876b6f258d800c5040fd206fecdc03b0f0de'},
 'fingerprint': '7e14037aaa1fb80696e9c89f66a9ece287ce60852406bf6e911b187e5d32cf9b',
 'module': 'verifier',
 'verified': True}


def strict_json(raw):
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError("Duplicate JSON object key")
            value[key] = item
        return value

    def nonfinite(value):
        raise ValueError("Non-finite JSON number")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def same(value, expected):
    return json.dumps(value, sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True, allow_nan=False)


def normalized_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def check(config_path, *, resume=False):
    root = EXECUTION_ROOT.resolve()
    issues = []
    checks = {}
    report = {"status": "BLOCKED", "exit_code": 1, "execution_status": "NOT_STARTED",
              "model_calls": 0, "provider_auth": "NOT_TESTED", "resume_requested": resume,
              "config_id": CONFIG_ID, "config_path": str(config_path.resolve()),
              "execution_root": str(root), "python_executable": sys.executable,
              "source_revisions": {"evaluation": EVALUATION_REVISION, "runner": RUNNER_REVISION,
                                   "verifier": VERIFIER_REVISION},
              "issues": issues, "checks": checks, "module_paths": {}, "plan": dict(PLAN)}
    protected = {Path(__file__).resolve(), config_path.resolve()}

    def issue(code, message):
        issues.append({"code": code, "message": message})

    def require(ok, code, message):
        if not ok:
            issue(code, message)
        return ok

    def relative_file(value, label):
        if not isinstance(value, str):
            issue("INVALID_PATH", label + " must be a relative path string")
            return None
        relative = Path(value)
        target = (root / relative).resolve()
        if relative.is_absolute() or ".." in relative.parts or not target.is_relative_to(root):
            issue("INVALID_PATH", label + " must stay inside the execution root")
            return None
        if target.name.casefold() == ".env":
            issue("INVALID_PATH", label + " must not refer to credentials")
            return None
        protected.add(target)
        return target

    def fixed(key, expected):
        require(key in config and same(config[key], expected), "CONFIG_MISMATCH", key + " differs from the frozen policy")

    try:
        config_raw = config_path.read_bytes()
        config = strict_json(config_raw)
        if not isinstance(config, dict):
            raise ValueError("Config must be a JSON object")
        report["config_sha256"] = hashlib.sha256(config_raw).hexdigest()
    except (OSError, ValueError, TypeError) as error:
        issue("CONFIG_ERROR", type(error).__name__ + ": " + str(error))
        return report, [], protected

    for key, expected in {**POLICY, "config_id": CONFIG_ID,
                          "benchmark_version": "team100-" + EVALUATION_REVISION,
                          "code_revision": RUNNER_REVISION, "runner_revision": RUNNER_REVISION,
                          "verifier_revision": VERIFIER_REVISION, "evaluation_revision": EVALUATION_REVISION,
                          "dependency_versions": VERSIONS, "plan": PLAN,
                          "benchmark_manifest": {"commit": EVALUATION_REVISION, "path": MANIFEST_PATH, "sha256": MANIFEST_SHA256},
                          "experiment_a_report": {"path": EXPERIMENT_A_PATH, "sha256": EXPERIMENT_A_SHA256},
                          "pilot_policy": {"path": PILOT_PATH, "sha256": PILOT_SHA256},
                          "verifier_provenance": EXPECTED_VERIFIER_PROVENANCE}.items():
        fixed(key, expected)
    checks["policy"] = not issues

    execution = config.get("execution")
    if not isinstance(execution, dict):
        issue("EXECUTION_MISMATCH", "execution must be an object")
        execution = {}
    require(Path(str(execution.get("root", ""))).resolve() == root, "EXECUTION_MISMATCH", "execution.root differs from the stable execution root")
    expected_python = root / ".venv/Scripts/python.exe"
    require(Path(sys.executable).resolve() == expected_python.resolve(), "PYTHON_MISMATCH", "Use the stable execution root's virtual-environment Python")
    require(Path(str(execution.get("python", ""))).resolve() == expected_python.resolve(), "EXECUTION_MISMATCH", "execution.python differs from the stable environment")
    require(execution.get("output_directory") == OUTPUT_DIRECTORY, "EXECUTION_MISMATCH", "execution.output_directory differs from the frozen output directory")
    require(Path.cwd().resolve() == root, "EXECUTION_MISMATCH", "Run preflight from the stable execution root")
    declared_heldout = root / OUTPUT_DIRECTORY
    heldout = declared_heldout.resolve()
    require(not declared_heldout.is_symlink() and heldout.is_relative_to(root), "OUTPUT_STATE", "The held-out output directory must not be a symlink or resolve outside the execution root")
    if heldout.exists():
        require(heldout.is_dir(), "OUTPUT_STATE", "The held-out output path must be a directory")
        require(resume, "OUTPUT_EXISTS", "Fresh start requires the held-out output directory to be absent; use --resume only for the original run")
    report["heldout_output_directory"] = str(heldout)
    report["output_directory_exists"] = heldout.exists()
    report["journal_inspected"] = False

    installed = {"python": platform.python_version()}
    for name in VERSIONS:
        if name == "python":
            continue
        try:
            installed[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            installed[name] = None
    report["dependency_versions"] = installed
    require(same(installed, VERSIONS), "DEPENDENCY_MISMATCH", "Actual Python or direct dependency versions differ from the pinned versions")

    lock_info = config.get("package_lock")
    if not isinstance(lock_info, dict):
        issue("PACKAGE_LOCK_ERROR", "package_lock must contain path and sha256")
        lock_info = {}
    lock_path = relative_file(lock_info.get("path"), "package_lock.path")
    lock_rows = {}
    if lock_path is not None:
        try:
            lock_raw = lock_path.read_bytes()
            require(re.fullmatch(r"[0-9a-f]{64}", str(lock_info.get("sha256", ""))) is not None and hashlib.sha256(lock_raw).hexdigest() == lock_info.get("sha256"), "PACKAGE_LOCK_ERROR", "Package-lock byte hash does not match")
            for line in lock_raw.decode("utf-8").splitlines():
                if not line.strip() or line.startswith("#"):
                    continue
                match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([^\s]+)", line)
                if match is None:
                    raise ValueError("The package lock must contain only plain name==version pins")
                name, version = match.groups()
                key = normalized_name(name)
                if key in lock_rows:
                    raise ValueError("Duplicate package-lock name")
                lock_rows[key] = version
                require(importlib.metadata.version(name) == version, "PACKAGE_LOCK_ERROR", "Installed version differs from locked package " + name)
            actual_rows = {normalized_name(dist.metadata["Name"]): dist.version for dist in importlib.metadata.distributions()}
            require(bool(lock_rows) and lock_rows == actual_rows, "PACKAGE_LOCK_ERROR", "The package lock must exactly cover the installed distributions")
            for name, version in VERSIONS.items():
                if name != "python":
                    require(lock_rows.get(normalized_name(name)) == version, "PACKAGE_LOCK_ERROR", "The package lock is missing a pinned direct dependency")
            report["package_lock"] = {"path": str(lock_path), "sha256": hashlib.sha256(lock_raw).hexdigest(), "packages": len(lock_rows)}
        except (OSError, ValueError, UnicodeError, importlib.metadata.PackageNotFoundError) as error:
            issue("PACKAGE_LOCK_ERROR", type(error).__name__ + ": " + str(error))

    sources_ok = True
    for group, field in (("runner", "runner_source_sha256"), ("evaluation", "evaluation_source_sha256")):
        expected_map = PINNED_SOURCE_SHA256[group]
        configured = config.get(field)
        sources_ok = require(isinstance(configured, dict) and same(configured, expected_map), "SOURCE_MAP_MISMATCH", field + " differs from the pinned Git object") and sources_ok
        for name, wanted in expected_map.items():
            path = relative_file(name, name)
            try:
                sources_ok = require(path is not None and path.is_file() and digest(path) == wanted, "SOURCE_BYTES_MISMATCH", name + " does not match its pinned raw bytes") and sources_ok
            except OSError:
                issue("SOURCE_BYTES_MISMATCH", name + " cannot be read")
                sources_ok = False
    try:
        actual_runner = {p.relative_to(root).as_posix() for p in (root / "LLM_pipeline").rglob("*.py") if "__pycache__" not in p.parts}
        actual_runner.add("LLM_pipeline/prompts/generic-v1.txt")
        sources_ok = require(actual_runner == set(PINNED_SOURCE_SHA256["runner"]), "SOURCE_MAP_MISMATCH", "Unexpected or missing runner Python source files") and sources_ok
    except OSError:
        issue("SOURCE_MAP_MISMATCH", "Runner source enumeration failed")
        sources_ok = False
    checks["source_bytes"] = sources_ok

    for name, wanted in PINNED_SOURCE_SHA256["verifier"].items():
        path = relative_file(name, name)
        try:
            sources_ok = require(path is not None and path.is_file() and digest(path) == wanted, "SOURCE_BYTES_MISMATCH", name + " does not match the pinned verifier") and sources_ok
        except OSError:
            issue("SOURCE_BYTES_MISMATCH", name + " cannot be read")
            sources_ok = False

    for relative, wanted, label in ((EXPERIMENT_A_PATH, EXPERIMENT_A_SHA256, "Experiment A"), (PILOT_PATH, PILOT_SHA256, "Pilot policy")):
        path = relative_file(relative, label)
        try:
            require(path is not None and path.is_file() and digest(path) == wanted, "EVIDENCE_MISMATCH", label + " bytes differ from the frozen evidence")
        except OSError:
            issue("EVIDENCE_MISMATCH", label + " cannot be read")

    if sources_ok:
        try:
            sys.path.insert(0, str(root))
            for name in ("evaluation", "verifier", "LLM_pipeline"):
                spec = importlib.util.find_spec(name)
                expected_path = root / name / "__init__.py"
                if spec is None or spec.origin is None or Path(spec.origin).resolve() != expected_path.resolve():
                    raise ValueError("Module import path differs from pinned source: " + name)
                report["module_paths"][name] = str(Path(spec.origin).resolve())
            verifier = importlib.import_module("verifier")
            provenance_module = importlib.import_module("evaluation.provenance")
            if Path(verifier.__file__).resolve() != (root / "verifier/__init__.py").resolve():
                raise ValueError("Imported verifier comes from a different root")
            actual_provenance = provenance_module.production_provenance(verifier)
            report["verifier_provenance"] = actual_provenance
            require(actual_provenance.get("verified") is True and actual_provenance.get("fingerprint") == VERIFIER_FINGERPRINT and same(actual_provenance, EXPECTED_VERIFIER_PROVENANCE), "VERIFIER_PROVENANCE_MISMATCH", "Actual verifier source provenance differs from published Experiment A")
        except Exception as error:
            issue("VERIFIER_IMPORT_ERROR", type(error).__name__ + ": " + str(error))
    else:
        issue("VERIFIER_IMPORT_SKIPPED", "Source validation failed; no production module was imported")

    tasks = []
    manifest = relative_file(MANIFEST_PATH, "manifest")
    try:
        raw = manifest.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == MANIFEST_SHA256, "MANIFEST_MISMATCH", "Manifest bytes differ from the frozen canonical input")
        tasks = [strict_json(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
        expected_ids = {f"{letter}{family}-0{variant}" for letter in "ABCDE" for family in range(1, 6) for variant in range(1, 5)}
        ids = [task["task_id"] for task in tasks]
        require(len(ids) == len(set(ids)) == 100 and set(ids) == expected_ids, "MANIFEST_MISMATCH", "Manifest must contain exactly the 100 unique family/variant IDs")
        dev_families = {"A2", "B3", "C1", "D1", "E2"}
        require(all(task.get("split") == ("dev" if task["task_id"].split("-")[0] in dev_families else "test") for task in tasks), "SPLIT_MISMATCH", "Manifest split differs from the frozen five-family development split")
        selected = [task for task in tasks if task["split"] == "test"]
        require(len(selected) == 80 and sum(task["split"] == "dev" for task in tasks) == 20, "SPLIT_MISMATCH", "The manifest must contain 80 test and 20 dev tasks")
        for task in selected:
            require(isinstance(task.get("schema_sql"), str) and isinstance(task.get("original_sql"), str), "MANIFEST_MISMATCH", "Every selected task must contain schema and original SQL strings")
        runs = [{"run_id": f"{CONFIG_ID}-{task['task_id']}-r{repeat}", "task_id": task["task_id"], "split": "test", "repeat": repeat, "config_id": CONFIG_ID,
                 "trace_path": str(heldout / f"{CONFIG_ID}-{task['task_id']}-r{repeat}.jsonl")}
                for repeat in (1, 2, 3) for task in selected]
        require(len(runs) == len({run["run_id"] for run in runs}) == 240 and all(run["split"] == "test" for run in runs), "PLAN_MISMATCH", "The pure local schedule must contain exactly 240 unique test runs")
        report["manifest"] = {"path": str(manifest), "sha256": hashlib.sha256(raw).hexdigest(), "tasks": len(tasks), "test": len(selected), "dev": len(tasks) - len(selected)}
        report["scheduled_runs"] = len(runs)
    except (OSError, ValueError, KeyError, TypeError, UnicodeError) as error:
        issue("MANIFEST_ERROR", type(error).__name__ + ": " + str(error))
        runs = []

    tool = config.get("preflight_tool")
    if tool is not None:
        if not isinstance(tool, dict):
            issue("PREFLIGHT_TOOL_MISMATCH", "preflight_tool must contain path and sha256")
        else:
            path = relative_file(tool.get("path"), "preflight_tool.path")
            try:
                wanted = tool.get("sha256")
                actual = digest(Path(__file__))
                require(isinstance(wanted, str) and re.fullmatch(r"[0-9a-f]{64}", wanted) is not None and wanted == actual and path is not None and digest(path) == actual, "PREFLIGHT_TOOL_MISMATCH", "The invoked and configured preflight scripts must match their frozen hash")
            except OSError:
                issue("PREFLIGHT_TOOL_MISMATCH", "The configured preflight script cannot be read")
    report["preflight_tool_sha256"] = digest(Path(__file__))
    if not issues:
        report["status"] = "FROZEN_OFFLINE_READY"
        report["exit_code"] = 0
    return report, runs, protected


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check the frozen 240-run held-out plan without starting any run or model request.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="Optional local preflight JSON receipt")
    parser.add_argument("--plan", type=Path, help="Optional pure local JSONL schedule; not runner logs")
    parser.add_argument("--resume", action="store_true", help="Allow the original held-out output directory to exist without reading its journal")
    args = parser.parse_args(argv)
    try:
        report, runs, protected = check(args.config, resume=args.resume)
    except Exception as error:
        report = {"status": "BLOCKED", "exit_code": 1, "execution_status": "NOT_STARTED", "model_calls": 0,
                  "provider_auth": "NOT_TESTED", "issues": [{"code": "PREFLIGHT_ERROR", "message": type(error).__name__ + ": " + str(error)}]}
        runs, protected = [], {args.config.resolve(), Path(__file__).resolve()}
    heldout = (EXECUTION_ROOT / OUTPUT_DIRECTORY).resolve()
    destinations = [path.resolve() for path in (args.output, args.plan) if path is not None]
    invalid_destination = len(destinations) != len(set(destinations))
    for path in destinations:
        invalid_destination = invalid_destination or path in protected or path == heldout or path.is_relative_to(heldout) or path.name.casefold() in {".env", ".runner.sqlite3", ".runner.lock"}
    if invalid_destination:
        report["status"], report["exit_code"] = "BLOCKED", 1
        report["issues"].append({"code": "UNSAFE_OUTPUT", "message": "Receipt and plan paths must be distinct from inputs, protected sources and held-out output"})
    if not invalid_destination:
        try:
            if args.output is not None:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_bytes((json.dumps(report, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8"))
            if args.plan is not None and report["exit_code"] == 0:
                args.plan.parent.mkdir(parents=True, exist_ok=True)
                args.plan.write_bytes("".join(json.dumps(row, ensure_ascii=True, allow_nan=False) + "\n" for row in runs).encode("utf-8"))
        except OSError as error:
            report["status"], report["exit_code"] = "BLOCKED", 1
            report["issues"].append({"code": "OUTPUT_ERROR", "message": type(error).__name__ + ": " + str(error)})
    print(json.dumps(report, indent=2, ensure_ascii=True, allow_nan=False))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
