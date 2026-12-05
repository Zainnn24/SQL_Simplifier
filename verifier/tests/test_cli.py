import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from verifier import verify


ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "verifier" / "examples" / "e2-wrong.json"


def run_case(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "verifier", "--case", str(path)],
        cwd=ROOT, capture_output=True, text=True,
    )


class DirectCheckCLITests(unittest.TestCase):
    def test_e2_request_prints_json_with_a_confirmed_witness(self):
        run = run_case(EXAMPLE)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "DIFFERENT")
        self.assertEqual((result["original_nodes"], result["candidate_nodes"]), (7, 3))
        witness = result["witness"]
        self.assertEqual(witness["original_rows"], [])
        self.assertEqual(witness["candidate_rows"], [[witness["row"]["row_id"]]])

    def test_invalid_sql_returns_the_same_result_as_the_api(self):
        request = json.loads(EXAMPLE.read_bytes())
        request["candidate_sql"] += " LIMIT 1"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "candidate with limit.json"
            path.write_text(json.dumps(request), encoding="utf-8")
            run = run_case(path)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), verify(**request))

    def test_bad_requests_report_a_cli_error_without_a_verdict(self):
        request = json.loads(EXAMPLE.read_bytes())
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            for contents, expected in [
                (None, "bad.json"),  # File does not exist yet.
                ("{", "line 1"),
                ("{}", "candidate_sql"),
                (json.dumps({**request, "candidate_sql": None}), "candidate_sql"),
                (json.dumps({**request, "timeout_ms": 0}), "timeout_ms"),
            ]:
                with self.subTest(contents=contents):
                    if contents is not None:
                        path.write_text(contents, encoding="utf-8")
                    run = run_case(path)
                    self.assertEqual(run.returncode, 2)
                    self.assertEqual(run.stdout, "")
                    self.assertIn(expected, run.stderr)
