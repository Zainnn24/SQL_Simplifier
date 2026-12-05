"""Run one candidate check with python -m verifier --case FILE."""

import argparse
import json
from pathlib import Path

from .checking import _validate_timeout_ms, verify


def _read_case(path: Path) -> dict:
    request = json.loads(path.read_bytes())
    sql_fields = ("schema_sql", "original_sql", "candidate_sql")
    if not isinstance(request, dict) or set(request) != {*sql_fields, "timeout_ms"}:
        raise ValueError(
            "expected a JSON object with exactly schema_sql, original_sql, candidate_sql and timeout_ms"
        )
    for field in sql_fields:
        if not isinstance(request[field], str):
            raise ValueError(f"{field} must be a string")
    _validate_timeout_ms(request["timeout_ms"])
    return request


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m verifier", description="Check one SQL rewrite.")
    parser.add_argument("--case", required=True, type=Path, metavar="FILE", help="JSON request file")
    args = parser.parse_args()
    try:
        request = _read_case(args.case)
    except (OSError, ValueError) as error:
        parser.error(f"{args.case}: {error}")

    # The CLI checks the request format. The public verifier owns every SQL
    # verdict, including INVALID_CANDIDATE and its diagnostic.
    result = verify(**request)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
