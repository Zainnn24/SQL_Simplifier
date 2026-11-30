import json
import re
from pathlib import Path

from .model import E2_COPY_FIRST_MODEL_ID, E2_SCRIPTED_MODEL_ID


def load_run_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    run_kind = config["run_kind"]
    if run_kind not in ("scripted", "model"):
        raise ValueError("run_kind must be scripted or model.")
    if (config["prompt_version"], config["output_parser"]) != (
        "generic-v1", "sql-or-single-fence-v1"
    ):
        raise ValueError("This runner expects the generic-v1 prompt and sql-or-single-fence-v1 parser.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", config["config_id"]):
        raise ValueError("The config ID must be a filename-safe identifier.")
    if type(config["solver_timeout_ms"]) is not int or config["solver_timeout_ms"] <= 0:
        raise ValueError("solver_timeout_ms must be a positive integer.")
    if (
        type(config["max_model_calls"]) is not int
        or config["max_model_calls"] != 4
        or config["transport_policy"] != "no_automatic_retry"
    ):
        raise ValueError("The runner expects a four-call budget and no automatic retries.")

    model_id = config["model_id"]
    if run_kind == "scripted":
        if model_id not in (E2_SCRIPTED_MODEL_ID, E2_COPY_FIRST_MODEL_ID):
            raise ValueError("Select a scripted E2 model.")
    else:
        if not isinstance(model_id, str) or not model_id.strip():
            raise ValueError("A live config requires an OpenAI model ID.")
        if type(config["model_timeout_s"]) is not int or config["model_timeout_s"] <= 0:
            raise ValueError("model_timeout_s must be a positive integer.")
        sampling = config["sampling"]
        if not isinstance(sampling, dict) or {"model", "input", "store"}.intersection(sampling):
            raise ValueError("sampling must be an object without model, input, or store overrides.")
    return config


def load_scripted_config(path: Path) -> dict:
    config = load_run_config(path)
    if config["run_kind"] != "scripted":
        raise ValueError("Expected a scripted run config.")
    return config
