import argparse
import json
import re
from contextlib import ExitStack
from pathlib import Path

from .config import load_run_config
from .e2_fixture import dummy_validate_input, dummy_verify
from .model import E2_COPY_FIRST_MODEL_ID, OpenAIModel, ScriptedModel
from .runner import run_task


_TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SQL simplification tasks in scripted or live mode.")
    commands = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--manifest", type=Path, required=True)
    common.add_argument("--config", type=Path, required=True)
    common.add_argument("--output", type=Path, required=True, help="Directory for the JSONL traces.")

    run = commands.add_parser("run", parents=[common], help="Run one development task.")
    run.add_argument("--task", required=True, help="ID of a development task in the manifest.")
    run.add_argument("--repeat", type=int, default=1)
    batch = commands.add_parser("batch", parents=[common], help="Run every task in the selected split.")
    batch.add_argument("--split", choices=("dev", "test"), required=True)
    batch.add_argument("--repeats", type=int, required=True)
    args = parser.parse_args()
    if args.command == "run":
        if not _TASK_ID.fullmatch(args.task):
            run.error("--task must be a filename-safe task ID")
        if args.repeat < 1:
            run.error("--repeat must be a positive integer")
    elif args.repeats < 1:
        batch.error("--repeats must be a positive integer")
    command = run if args.command == "run" else batch

    try:
        config = load_run_config(args.config)
        tasks = [
            json.loads(line)
            for line in args.manifest.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        scheduled = _schedule_runs(tasks, config, args)
        for _, _, trace_path in scheduled:
            if trace_path.exists() or trace_path.is_symlink():
                raise ValueError(f"A trace already exists at {trace_path}. Use a fresh --output directory.")

        accepted = 0
        with ExitStack() as resources:
            if config["run_kind"] == "model":
                client, validate_input, verify = _live_components(config)
                resources.callback(client.close)
            else:
                client = None
                validate_input, verify = dummy_validate_input, dummy_verify

            args.output.mkdir(parents=True, exist_ok=True)
            for task, repeat, trace_path in scheduled:
                model = _new_model(task, config, client)
                with trace_path.open("x", encoding="utf-8", newline="\n") as log:
                    summary = run_task(
                        task, config, repeat=repeat, model=model,
                        validate_input=validate_input, verify=verify, log=log,
                    )
                accepted += summary["accepted"]
                print(f"{task['task_id']} {summary['terminal_reason']} after {summary['calls_used']} calls")
                print(trace_path)
    except FileExistsError:
        command.error("the trace path already exists. Use a fresh --output directory.")
    except (OSError, ValueError, KeyError, TypeError) as error:
        command.error(str(error))

    if args.command == "batch":
        print(f"Batch finished with {accepted}/{len(scheduled)} runs accepted.")
    return 0 if accepted == len(scheduled) else 1


def _schedule_runs(tasks: list[dict], config: dict, args: argparse.Namespace) -> list[tuple[dict, int, Path]]:
    if args.command == "run":
        selected = [task for task in tasks if task["task_id"] == args.task]
        if len(selected) != 1:
            raise ValueError(f"The manifest must contain exactly one record for {args.task}.")
        if selected[0]["split"] != "dev":
            raise ValueError(f"Task {args.task} must be in the development split for this command.")
        repeats = (args.repeat,)
    else:
        selected = [task for task in tasks if task["split"] == args.split]
        if not selected:
            raise ValueError(f"The manifest contains no tasks in the {args.split} split.")
        repeats = range(1, args.repeats + 1)

    task_ids = [task["task_id"] for task in selected]
    if any(not isinstance(task_id, str) or not _TASK_ID.fullmatch(task_id) for task_id in task_ids):
        raise ValueError("Selected records must have filename-safe task IDs.")
    if len(set(task_ids)) != len(task_ids):
        raise ValueError("Each selected task ID must occur exactly once in the manifest.")
    if config["run_kind"] == "scripted" and task_ids != ["E2-01"]:
        raise ValueError("The scripted model configs use the E2-01 fixture.")
    required_sql = ["schema_sql", "original_sql"]
    if config["run_kind"] == "scripted" and config["model_id"] == E2_COPY_FIRST_MODEL_ID:
        required_sql.append("reference_sql")
    for task in selected:
        for field in required_sql:
            if not isinstance(task.get(field), str):
                raise ValueError(f"Task {task['task_id']} needs a string for {field}.")

    scheduled = [
        (task, repeat, args.output / f"{config['config_id']}-{task['task_id']}-r{repeat}.jsonl")
        for repeat in repeats
        for task in selected
    ]
    if len({path for _, _, path in scheduled}) != len(scheduled):
        raise ValueError("Selected task IDs must produce distinct trace paths.")
    return scheduled


def _live_components(config: dict):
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
    return client, validate_input, verify


def _new_model(task: dict, config: dict, client) -> OpenAIModel | ScriptedModel:
    model_id = config["model_id"]
    if client is not None:
        return OpenAIModel(client, model_id, config["sampling"])
    if model_id == E2_COPY_FIRST_MODEL_ID:
        return ScriptedModel((task["original_sql"], task["reference_sql"]), model_id=model_id)
    return ScriptedModel()


if __name__ == "__main__":
    raise SystemExit(main())
