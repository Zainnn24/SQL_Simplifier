import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.scorer import score_logs
from LLM_pipeline.journal import open_journal


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "LLM_pipeline" / "fixtures"
MANIFEST = FIXTURES / "e2-01.jsonl"
CONFIG = FIXTURES / "e2-scripted-v1.json"
RUN_ID = "e2-scripted-v1-E2-01"


def run_batch(output, *, repeats=1, resume=False, setup="", config=CONFIG):
    entrypoint = [
        "-c", "import os\nimport LLM_pipeline.__main__ as cli\n" + setup + "\nraise SystemExit(cli.main())",
    ]
    arguments = [
        "batch", "--manifest", str(MANIFEST), "--split", "dev", "--repeats", str(repeats),
        "--config", str(config), "--output", str(output),
    ]
    if resume:
        arguments.append("--resume")
    return subprocess.run(
        [sys.executable, "-B", *entrypoint, *arguments],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30,
    )


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class RecoveryTest(unittest.TestCase):
    def test_resume_counts_pending_dispatch_once_and_continues_batch(self):
        interrupt = """\
class InterruptedModel(cli.ScriptedModel):
    def generate(self, prompt):
        if self.prompts:
            os._exit(97)
        return super().generate(prompt)

cli._new_model = lambda *args: InterruptedModel()
"""
        with TemporaryDirectory() as directory:
            output = Path(directory)
            first = output / f"{RUN_ID}-r1.jsonl"
            second = output / f"{RUN_ID}-r2.jsonl"
            self.assertEqual(run_batch(output, repeats=2, setup=interrupt).returncode, 97)
            self.assertFalse(first.exists())
            self.assertFalse(second.exists())

            blocked = run_batch(output, repeats=2)
            self.assertEqual(blocked.returncode, 2, blocked.stderr)
            self.assertIn("Use --resume", blocked.stderr)
            resumed = run_batch(output, repeats=2, resume=True)
            self.assertEqual(resumed.returncode, 1, resumed.stderr)
            attempt, pending, end = records(first)
            self.assertEqual(attempt["check_result"]["status"], "DIFFERENT")
            self.assertEqual(pending["attempt_no"], 2)
            self.assertEqual(pending["outcome"], "INCOMPLETE")
            self.assertIn("start_day=9, end_day=10", pending["feedback"])
            self.assertIsNone(pending["check_result"])
            self.assertIsNone(pending["input_tokens"])
            self.assertEqual((end["terminal_reason"], end["calls_used"]), ("INCOMPLETE", 2))
            self.assertFalse(end["token_accounting_complete"])
            self.assertEqual(records(second)[-1]["terminal_reason"], "ACCEPTED")
            report = score_logs(MANIFEST, output, config_paths=[CONFIG], split="dev", repeats=(1, 2))
            self.assertEqual(report["integrity"]["issues"], [])

            snapshots = [path.read_bytes() for path in (first, second)]
            resumed = run_batch(
                output, repeats=2, resume=True, setup="cli._new_model = lambda *args: os._exit(98)",
            )
            self.assertEqual(resumed.returncode, 1, resumed.stderr)
            self.assertEqual([path.read_bytes() for path in (first, second)], snapshots)

    def test_resume_retains_a_received_response_when_verifier_is_interrupted(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            stopped = run_batch(output, setup="cli.dummy_verify = lambda *args, **kwargs: os._exit(97)")
            self.assertEqual(stopped.returncode, 97, stopped.stderr)
            resumed = run_batch(output, resume=True, setup="cli._new_model = lambda *args: os._exit(98)")
            self.assertEqual(resumed.returncode, 1, resumed.stderr)

            attempt, end = records(output / f"{RUN_ID}-r1.jsonl")
            self.assertEqual(attempt["outcome"], "INCOMPLETE")
            self.assertEqual(attempt["raw_response"], "SELECT row_id FROM jobs WHERE end_day >= 10")
            self.assertEqual(attempt["candidate_sql"], attempt["raw_response"])
            self.assertEqual(end["calls_used"], 1)
            self.assertTrue(end["token_accounting_complete"])

    def test_resume_preserves_acceptance_when_only_run_end_was_missing(self):
        interrupt = """\
import LLM_pipeline.runner as runner
original_write = runner.write_record

def interrupted_write(log, identity, record_type, **fields):
    if record_type == "run_end":
        os._exit(97)
    return original_write(log, identity, record_type, **fields)

runner.write_record = interrupted_write
"""
        with TemporaryDirectory() as directory:
            output = Path(directory)
            self.assertEqual(run_batch(output, setup=interrupt).returncode, 97)
            resumed = run_batch(output, resume=True, setup="cli._new_model = lambda *args: os._exit(98)")
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            first, second, end = records(output / f"{RUN_ID}-r1.jsonl")
            self.assertEqual(first["check_result"]["status"], "DIFFERENT")
            self.assertEqual((end["terminal_reason"], end["calls_used"]), ("ACCEPTED", 2))
            self.assertEqual(end["selected_sql"], second["candidate_sql"])

    def test_resume_checks_run_inputs(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            self.assertEqual(run_batch(output).returncode, 0)
            config = json.loads(CONFIG.read_text(encoding="utf-8"))
            config["solver_timeout_ms"] += 1
            changed = output / "changed-config.json"
            changed.write_text(json.dumps(config), encoding="utf-8")
            result = run_batch(output, resume=True, config=changed)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("Task or config differs", result.stderr)

    def test_second_runner_cannot_resume_active_output(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            with open_journal(output):
                result = run_batch(output, resume=True, setup="cli._new_model = lambda *args: os._exit(98)")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("Another runner is using", result.stderr)
