# Frozen Windows held-out runbook

These are future manual commands. This preparation round made **zero API calls**, did not execute the held-out batch, and did not inspect credentials. The current receipt reports `FROZEN_OFFLINE_READY`, no issues, 240 scheduled runs, `provider_auth: NOT_TESTED`, and `journal_inspected: false`. This status confirms local frozen policy, source, dependencies and schedule; it does not confirm authentication or authorize a live run.

## Frozen sources and environment

| Component | Fixed Git commit | Source |
| --- | --- | --- |
| Evaluation and canonical benchmark | `4124a47e95cb8b9246fd345a648d9905b71d64aa` | Evaluation tree and `evaluation/team100/team100.jsonl` |
| Runner and prompt | `afb125d91bce30aafa12f6409aed0f1974665a90` | `LLM_pipeline/` |
| Production verifier | `846e9f30ef596f9dcafa0d02b3a78748b386e5f4` | `verifier/` |
| Archived development pilot logs | `dd54f5e643d908a9854b62c217a7029d661bfcd8` | `results/team-dev-pilot-terra-v1/` |
| Archived development pilot config | `58ec4a227b0fe46ca38933f350cd5d4b41d89c70` | `LLM_pipeline/fixtures/team-dev-pilot-terra-v1.json` |

Reuse the prepared execution directory below. It is separate from the project Git checkout. Source preparation exported raw Git object bytes, preserving LF, and overlaid the fixed runner and verifier trees; it did not merge branches. For a separate reconstruction, use a byte-preserving importer (`subprocess.run(..., stdout=PIPE).stdout` and `Path.write_bytes`, or binary Git archive extraction). Avoid Windows PowerShell text redirection and text decoding/re-encoding of source blobs. A new execution path requires a separately reviewed freeze; do not overwrite this environment or change its config to bypass a failed gate.

The exact interpreter is `C:\Users\Martin\Desktop\ECE 1724 Verification\execution\team-test-terra-v1\.venv\Scripts\python.exe`: Python **3.13.7**, OpenAI SDK **2.8.0**, python-dotenv **0.21.0**, DuckDB **2.0.1**, SQLGlot **30.35.0**, and z3-solver **5.4.1.0**. The 22 installed distributions are frozen in `evaluation/experiment_b/heldout/requirements.lock.txt`; preflight compares the entire installed set with that lock. Use this environment and lock, not `verifier/requirements.txt`, to preserve the experiment dependencies.

The config and receipt record byte hashes for the manifest, helper, package lock, source files and published Experiment A evidence. The manifest hash is `dbdf74076486dd20d925631e0bd1143aa8352334d60e185d51152163801e28fd`; the verifier fingerprint must remain `7e14037aaa1fb80696e9c89f66a9ece287ce60852406bf6e911b187e5d32cf9b`. The frozen helper hash is `9a941824378c0294a9d24ebea8317ccac27a3029fc1c38661bf25cfde8cbb791`.

The held-out plan is **80 test tasks x repetitions 1, 2, 3 = 240 runs**, with **zero development runs**, at most **4 dispatched requests per run / 960 overall**, and no automatic transport retries. The model is `gpt-6.1-terra`, reasoning effort `none`, maximum output tokens `256`, prompt `generic-v1`, parser `sql-or-single-fence-v1`, solver timeout `5000 ms`, and model timeout `60 s`. Preserve the complete frozen config, including metadata, across start and resume.

Failure handling remains the pinned pilot runner policy: `API_ERROR` stops the current run immediately without a transport retry. `OUTPUT_ERROR`, `DIFFERENT`, `INVALID_CANDIDATE`, and an equivalent candidate that is not smaller can use the remaining four-call budget. `INVALID_INPUT`, `UNSAT_SCHEMA`, `INCONCLUSIVE` and `REPLAY_ERROR` stop the run. Budget exhaustion selects the original SQL and counts as final simplification failure. A provider response marked incomplete is parsed and checked as returned; it is distinct from journal recovery `INCOMPLETE`.

## PowerShell setup and mandatory offline gate

Copy this setup into the PowerShell session used for any command below. Defining the function does not run a batch. The helper performs no provider authentication, model requests or journal inspection; it may write only the named local receipt and schedule.

```powershell
$ErrorActionPreference = 'Stop'
$ExecutionRoot = 'C:\Users\Martin\Desktop\ECE 1724 Verification\execution\team-test-terra-v1'
$FrozenPython = 'C:\Users\Martin\Desktop\ECE 1724 Verification\execution\team-test-terra-v1\.venv\Scripts\python.exe'
$FreezeDirectory = Join-Path $ExecutionRoot 'evaluation\experiment_b\heldout'
$FrozenConfig = Join-Path $FreezeDirectory 'team-test-terra-v1.json'
$Manifest = Join-Path $ExecutionRoot 'evaluation\team100\team100.jsonl'
$Preflight = Join-Path $ExecutionRoot 'evaluation\experiment_b\preflight.py'
$HeldoutLogs = Join-Path $ExecutionRoot 'results\team-test-terra-v1'
$Receipt = Join-Path $FreezeDirectory 'offline_preflight.json'
$Schedule = Join-Path $FreezeDirectory 'schedule.jsonl'
$FrozenHelperSha = '9a941824378c0294a9d24ebea8317ccac27a3029fc1c38661bf25cfde8cbb791'
$FrozenConfigSha = 'c660b49a81c08197949314015e4850fd238af537af715080cf9bb72850ef62c0'
Set-Location -LiteralPath $ExecutionRoot

function Invoke-FrozenPreflight {
    param([switch]$Resume)
    $ActualHelperSha = (Get-FileHash -LiteralPath $Preflight -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ActualHelperSha -ne $FrozenHelperSha) { throw 'Frozen preflight helper hash mismatch.' }
    $ActualConfigSha = (Get-FileHash -LiteralPath $FrozenConfig -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ActualConfigSha -ne $FrozenConfigSha) { throw 'Frozen config byte hash mismatch.' }
    $PreflightArguments = @('-B', $Preflight, '--config', $FrozenConfig, '--output', $Receipt, '--plan', $Schedule)
    if ($Resume) { $PreflightArguments += '--resume' }
    & $FrozenPython @PreflightArguments
    if ($LASTEXITCODE -ne 0) { throw 'Offline preflight failed. Do not start or resume the batch.' }
    $Gate = Get-Content -LiteralPath $Receipt -Raw | ConvertFrom-Json
    if ($Gate.status -ne 'FROZEN_OFFLINE_READY' -or @($Gate.issues).Count -ne 0 -or $Gate.scheduled_runs -ne 240) {
        throw 'Offline preflight receipt is not an accepted 240-run plan.'
    }
}
```

## Future fresh start: live API requests

Only when the user chooses to begin the paid held-out experiment, manually create the execution root's `.env` in an editor outside Git: `C:\Users\Martin\Desktop\ECE 1724 Verification\execution\team-test-terra-v1\.env`. Set `OPENAI_API_KEY` there. The pinned runner reads this file only; a process environment variable or a `.env` in the project checkout does not replace it. Never print the file, paste the key into chat, commit it, or include it in an archive. No authentication has been tested in this preparation round.

The output directory must be absent for a fresh start. Do not create it beforehand. Run the offline gate immediately before the live command and stop on any failure.

```powershell
if (Test-Path -LiteralPath $HeldoutLogs) { throw 'Existing output: use the resume procedure for the original experiment.' }
Invoke-FrozenPreflight
& $FrozenPython -B -m LLM_pipeline batch --manifest $Manifest --config $FrozenConfig --split test --repeats 3 --output $HeldoutLogs
if ($LASTEXITCODE -ne 0) { throw 'Batch stopped. Preserve all output and follow the resume procedure.' }
```

The runner's `--repeats 3` schedules repetitions **1, 2 and 3**. It is not the scorer's `--repeats 1 2 3` syntax. Do not launch a second batch process or switch to a fresh output directory to work around an interruption; that could start duplicate paid work.

## Future resume: same experiment and output directory

Preserve the **entire** original output directory, including `.runner.sqlite3`, `.runner.lock` and JSONL traces. Keep the exact manifest, complete config, source and environment unchanged. Do not delete state files, edit traces, or copy only the JSONL files into a new directory.

```powershell
if (-not (Test-Path -LiteralPath $HeldoutLogs -PathType Container)) { throw 'Resume requires the original output directory.' }
Invoke-FrozenPreflight -Resume
& $FrozenPython -B -m LLM_pipeline batch --manifest $Manifest --config $FrozenConfig --split test --repeats 3 --output $HeldoutLogs --resume
if ($LASTEXITCODE -ne 0) { throw 'Resume stopped. Retain the original state and investigate the reported error.' }
```

Use helper `--resume` only when the original output directory exists. It merely permits that directory to exist: **it does not inspect the journal, acquire the runner lock or approve recovery**. The actual runner validates the exclusive OS lock, task/config fingerprints, journal and trace consistency before dispatch. An active process or inconsistent state must be investigated, not bypassed.

Completed terminal runs are skipped. A dispatched request whose outcome cannot be safely reconstructed is recorded as `INCOMPLETE` and is **not redispatched**; its dispatched call still consumes budget. Interrupted runs with earlier completed retryable attempts can also close as `INCOMPLETE` rather than automatically using their remaining budget. Existing `API_ERROR` terminal runs are not retried. Resume may call the model only for previously unstarted runs. Preserve these failures in scoring.

## Future offline scoring: no model calls

After the batch has stopped, run the gate with `-Resume` for the existing output, then score the same planned 240 slots. Put reports outside the input log directory. Scoring does not run a model or reverify SQL; it validates and scores the recorded contracts. Missing runs remain in the denominator and make log integrity incomplete.

```powershell
if (-not (Test-Path -LiteralPath $HeldoutLogs -PathType Container)) { throw 'No original held-out output directory to score.' }
Invoke-FrozenPreflight -Resume
& $FrozenPython -B -m evaluation score --manifest $Manifest --logs $HeldoutLogs --config $FrozenConfig --split test --repeats 1 2 3 --expected-tasks-per-repeat 80 --output (Join-Path $FreezeDirectory 'score.json') --summary (Join-Path $FreezeDirectory 'summary.txt')
if ($LASTEXITCODE -ne 0) { throw 'Scoring reports incomplete or invalid evidence. Keep the report and original logs; do not call it a complete experiment.' }
```

Retain the frozen config, manifest, package lock, helper, receipt, schedule and scoring outputs with the entire run state. Keep credentials out of the retained artifacts. A successful score command confirms log integrity, not that every run simplified successfully or that every token count is known; report those outcomes separately.

## Historical pilot evidence

The archived development pilot contains 20 historical model runs. Offline scoring found complete logs, 20/20 first and final simplifications, and no recovery cases; the independent offline recheck matched all 20 recorded results in the frozen Windows environment. These checks made no new model calls. The original pilot declared Python 3.12.7; the offline recheck and held-out environment use Python 3.13.7.

The original live pilot process's actual DuckDB version, verifier commit and verifier fingerprint remain **UNCONFIRMED**; exact live prompt text was not archived in its traces. The current successful offline replay cannot retroactively establish that live provenance. Keep this limitation separate from the new environment's verified source hashes and published Experiment A evidence.
