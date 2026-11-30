import argparse
import json
import re
from pathlib import Path

from .config import load_run_config
from .e2_fixture import dummy_validate_input, dummy_verify
from .model import E2_COPY_FIRST_MODEL_ID, OpenAIModel, ScriptedModel
from .runner import run_task


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a development task in scripted or live mode.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run one task and write its JSONL trace.")
    run.add_argument("--manifest", type=Path, required=True)
    run.add_argument("--task", required=True, help="ID of a development task in the manifest.")
    run.add_argument("--repeat", type=int, default=1)
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True, help="Directory for the new trace.")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.task):
        run.error("--task must be a filename-safe task ID")
    if args.repeat < 1:
        run.error("--repeat must be a positive integer")

    try:
        config = load_run_config(args.config)
        tasks = [
            json.loads(line)
            for line in args.manifest.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        matches = [task for task in tasks if task["task_id"] == args.task]
        if len(matches) != 1:
            raise ValueError(f"The manifest must contain exactly one record for {args.task}.")

        task = matches[0]
        if task["split"] != "dev":
            raise ValueError(f"Task {args.task} must be in the development split for this command.")
        model_id = config["model_id"]
        if config["run_kind"] == "model":
            try:
                from verifier import validate_input, verify
            except ImportError as error:
                raise ValueError(
                    "Live mode requires verifier.validate_input and verifier.verify. "
                    f"The verifier import failed with {error}."
                ) from error

            try:
                from dotenv import dotenv_values
                from openai import OpenAI
            except ImportError as error:
                raise ValueError("Live mode requires the openai and python-dotenv packages.") from error

            env_file = Path(__file__).resolve().parents[1] / ".env"
            api_key = dotenv_values(env_file, interpolate=False).get("OPENAI_API_KEY")
            if not api_key:
                raise ValueError(f"Set OPENAI_API_KEY in {env_file}.")
            client = OpenAI(api_key=api_key, max_retries=0, timeout=config["model_timeout_s"])
            model = OpenAIModel(client, model_id, config["sampling"])
        else:
            if args.task != "E2-01":
                raise ValueError("The scripted model configs use the E2-01 fixture.")
            validate_input, verify = dummy_validate_input, dummy_verify
            if model_id == E2_COPY_FIRST_MODEL_ID:
                model = ScriptedModel((task["original_sql"], task["reference_sql"]), model_id=model_id)
            else:
                model = ScriptedModel()

        args.output.mkdir(parents=True, exist_ok=True)
        trace_path = args.output / f"{config['config_id']}-{args.task}-r{args.repeat}.jsonl"
        with trace_path.open("x", encoding="utf-8", newline="\n") as log:
            summary = run_task(
                task, config, repeat=args.repeat, model=model,
                validate_input=validate_input, verify=verify, log=log,
            )
    except FileExistsError:
        run.error("the trace path already exists; use a fresh --output directory")
    except (OSError, ValueError, KeyError, TypeError) as error:
        run.error(str(error))

    print(f"{args.task} {summary['terminal_reason']} after {summary['calls_used']} calls")
    print(trace_path)
    return 0 if summary["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
