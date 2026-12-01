import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "LLM_pipeline" / "fixtures"


def run_scripted_batch(manifest: Path, output: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable, "-B", "-m", "LLM_pipeline", "batch",
            "--manifest", str(manifest), "--split", "dev", "--repeats", "2",
            "--config", str(FIXTURES / "e2-scripted-v1.json"), "--output", str(output),
        ],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )


class BatchCliTest(unittest.TestCase):
    def test_batch_selects_split_and_restarts_scripted_model_for_each_repeat(self):
        task = json.loads((FIXTURES / "e2-01.jsonl").read_text(encoding="utf-8"))
        held_out = {**task, "task_id": "held-out-01", "split": "test"}
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            manifest = folder / "mixed.jsonl"
            manifest.write_text(json.dumps(task) + "\n" + json.dumps(held_out) + "\n", encoding="utf-8")
            output = folder / "traces"

            result = run_scripted_batch(manifest, output)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Batch finished with 2/2 runs accepted.", result.stdout)
            self.assertEqual(len(list(output.glob("*.jsonl"))), 2)
            for repeat in (1, 2):
                with self.subTest(repeat=repeat):
                    run_id = f"e2-scripted-v1-E2-01-r{repeat}"
                    lines = (output / f"{run_id}.jsonl").read_text(encoding="utf-8").splitlines()
                    records = list(map(json.loads, lines))
                    first, second, terminal = records
                    self.assertEqual([record["record_type"] for record in records], ["attempt", "attempt", "run_end"])
                    self.assertEqual({record["task_id"] for record in records}, {"E2-01"})
                    self.assertEqual({record["run_id"] for record in records}, {run_id})
                    self.assertEqual({record["repeat"] for record in records}, {repeat})
                    self.assertIsNone(first["feedback"])
                    self.assertEqual(first["check_result"]["status"], "DIFFERENT")
                    self.assertEqual(second["check_result"]["status"], "EQUIVALENT")
                    self.assertEqual(terminal["terminal_reason"], "ACCEPTED")

    def test_batch_checks_all_trace_paths_before_starting(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            existing = output / "e2-scripted-v1-E2-01-r2.jsonl"
            existing.write_bytes(b"existing trace\n")

            result = run_scripted_batch(FIXTURES / "e2-01.jsonl", output)

            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("A trace already exists", result.stderr)
            self.assertEqual(list(output.glob("*.jsonl")), [existing])
            self.assertEqual(existing.read_bytes(), b"existing trace\n")
