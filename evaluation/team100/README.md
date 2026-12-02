# Frozen team100 acceptance

Windows reproduction on 2026-12-01, using these exact source objects:

| Contribution | Commit | Export |
| --- | --- | --- |
| Martin | `cc6597aa7fe6fe17744b906f7138357062d667d9` | Complete evaluation, seed data and individual receipt |
| David | `846e9f30ef596f9dcafa0d02b3a78748b386e5f4` | `verifier/`, including production code, 32 tasks and reviews |
| Alvin | `afb125d91bce30aafa12f6409aed0f1974665a90` | `LLM_pipeline/benchmark/`, 36 tasks and reviews |

Environment: Windows 11 (10.0.22631), Python 3.13.7, DuckDB 2.0.1,
SQLGlot 30.35.0 and z3-solver 5.4.1.0, pinned by `evaluation/requirements.txt`.
Only local DuckDB/Z3 checks ran; no model or Experiment B was run.

All five commands below returned 0. Draft is DRAFT; formal is FORMAL_PASSED
with zero issues, 100 APPROVED reviews, 100 real EQUIVALENT reference checks
with strict node reductions, and 20 dev / 80 test tasks. All 225 sample checks,
25 seed triples and 20 CHECK-removal tests passed. Production A completed
30 full-range checks, 23 bounded checks and 364 row comparisons, with 19/19
confirmed disagreement replays and zero false-equivalent, false-different or
other discrepancies. Separate calibration replay was 1/1. Regressions passed
34/34 verifier tests and 202/202 evaluation tests.

| Frozen input | SHA-256 |
| --- | --- |
| `team100.jsonl` | `dbdf74076486dd20d925631e0bd1143aa8352334d60e185d51152163801e28fd` |
| `team100_reviews.jsonl` | `d35e31ad95943d691e27559c36e4bfdcc7ff6f29ea75935ca48612bac64df220` |

The other artifacts are `experiment_a_production.json`, `team100_draft.json`
and `team100_formal.json`. Their input/evidence hashes refer to the actual
bytes in this package. Earlier individual tasks and reports remain unchanged.
The root `.gitattributes` applies LF only within this publication directory.

## Rebuild in an isolated directory

The measured run exported Git blobs directly, avoiding checkout filters. The
equivalent file-based archive method below was also checked against raw David
blobs. Disable automatic CRLF conversion for exports: verifier provenance hashes
actual Python source bytes. Use Python 3.13.7 with the pinned evaluation packages.
Run this PowerShell block from a source checkout containing the three commits;
its existing `.venv` must have those exact versions.

```powershell
git fetch origin Martin David Alvin
$teamPython = (Resolve-Path .\.venv\Scripts\python.exe).Path
$teamStage = Join-Path $env:TEMP ("sql-team100-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $teamStage | Out-Null
git -c core.autocrlf=false archive --format=tar -o "$teamStage/martin.tar" cc6597aa7fe6fe17744b906f7138357062d667d9
tar -xf "$teamStage/martin.tar" -C $teamStage
git -c core.autocrlf=false archive --format=tar -o "$teamStage/david.tar" 846e9f30ef596f9dcafa0d02b3a78748b386e5f4 verifier
tar -xf "$teamStage/david.tar" -C $teamStage
git -c core.autocrlf=false archive --format=tar -o "$teamStage/alvin.tar" afb125d91bce30aafa12f6409aed0f1974665a90 LLM_pipeline/benchmark
tar -xf "$teamStage/alvin.tar" -C $teamStage
Set-Location -LiteralPath $teamStage
@'
from pathlib import Path
import hashlib, json, re
folders = [Path('evaluation'), Path('verifier'), Path('LLM_pipeline/benchmark')]
tasks = [json.loads(p.read_text(encoding='utf-8')) for d in folders
         for p in sorted(d.glob('*.json'))
         if re.fullmatch(r'[A-E][1-5]-0[1-4]\.json', p.name)]
reviews = [json.loads(line) for d in folders
           for line in (d/'benchmark_reviews.jsonl').read_text(encoding='utf-8').splitlines()
           if line.strip()]
expected = ['dbdf74076486dd20d925631e0bd1143aa8352334d60e185d51152163801e28fd',
            'd35e31ad95943d691e27559c36e4bfdcc7ff6f29ea75935ca48612bac64df220']
for name, rows, wanted in zip(['team100.jsonl','team100_reviews.jsonl'],
                              [tasks,reviews], expected):
    assert len(rows) == len({r['task_id'] for r in rows}) == 100
    rows.sort(key=lambda r:r['task_id'])
    data = ''.join(json.dumps(r, ensure_ascii=False, allow_nan=False)+'\n'
                   for r in rows).encode('utf-8')
    assert hashlib.sha256(data).hexdigest() == wanted
    Path(name).write_bytes(data)
    print(name, wanted)
'@ | & $teamPython -B -
```

This preserves source field order and review text, uses default JSON separators
(no `sort_keys` or compact separators), sorts records by task_id, and writes
UTF-8 without BOM with one LF per record. The source counts are 32/32/36 tasks
and matching review counts. Do not overwrite the old individual input files.

## Reproduce from the integration root

```powershell
& $teamPython -B -m evaluation check-verifier --fixtures evaluation/verifier_cases.jsonl --timeout-ms 5000 --output experiment_a_production.json
& $teamPython -B -m evaluation validate-benchmark --manifest team100.jsonl --reviews team100_reviews.jsonl --mode draft --output team100_draft.json
& $teamPython -B -m evaluation validate-benchmark --manifest team100.jsonl --reviews team100_reviews.jsonl --mode formal --experiment-a-report experiment_a_production.json --timeout-ms 5000 --output team100_formal.json
& $teamPython -B -m unittest discover -s verifier/tests -q
& $teamPython -B -m unittest discover -s evaluation/tests -q
```

Formal acceptance must use the newly generated A report and its matching source
fingerprint; the archived individual A report describes a different integration.
Confirmed solver witnesses may vary while remaining legal and distinguishing.
Reconcile the actual A hash with the formal report rather than editing hashes.
