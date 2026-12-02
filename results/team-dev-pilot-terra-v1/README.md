# Team development pilot handoff

The live pilot accepted all 20 development tasks on the first model call. The scorer reported zero log integrity issues, 143 predicate nodes removed, 3,437 input tokens, and 413 output tokens. The 20 original JSONL files are in this directory.

| Input | Revision or path |
| --- | --- |
| Runner | `afb125d91bce30aafa12f6409aed0f1974665a90` |
| Config commit | `58ec4a227b0fe46ca38933f350cd5d4b41d89c70` on `Alvin` |
| Config path | `LLM_pipeline/fixtures/team-dev-pilot-terra-v1.json` |
| Manifest commit | `4124a47e95cb8b9246fd345a648d9905b71d64aa` on `Martin` |
| Manifest path | `evaluation/team100/team100.jsonl` |
| Manifest SHA-256 | `dbdf74076486dd20d925631e0bd1143aa8352334d60e185d51152163801e28fd` |

The live process’s imported verifier revision and actual DuckDB version are unconfirmed. The verifier tree in the runner checkout is `c134f0bf7e87587d246d2c254ef94ddd2f551c50` from `0f932667b5b34d081cb08114f50bf43257f6b2d6`.

The offline recheck used that verifier checkout and DuckDB 2.0.1 with zero API calls. All 20 saved candidates reproduced the exact preflight and verifier results, including predicate node counts. The report includes the SHA-256 of each original trace. [Per-task replay results](duckdb-2.0.1-replay.json)

## Original PowerShell command

```powershell
git fetch origin Martin
$config = 'LLM_pipeline/fixtures/team-dev-pilot-terra-v1.json'
$pin = (Get-Content -LiteralPath $config -Raw | ConvertFrom-Json).benchmark_manifest
$manifest = Join-Path $env:TEMP 'sql-team100-4124a47.jsonl'

.\.venv\Scripts\python.exe -B -c "import hashlib,pathlib,subprocess,sys; ref,src,sha,dst=sys.argv[1:]; data=subprocess.check_output(['git','cat-file','blob',ref+':'+src]); assert hashlib.sha256(data).hexdigest()==sha, 'Manifest checksum mismatch'; pathlib.Path(dst).write_bytes(data)" $pin.commit $pin.path $pin.sha256 $manifest
if ($LASTEXITCODE -ne 0) { throw 'Manifest verification failed' }

.\.venv\Scripts\python.exe -B -m LLM_pipeline batch --manifest "$manifest" --split dev --repeats 1 --config "$config" --output results/team-dev-pilot-terra-v1
```

The 80 held-out tasks remain on hold pending the independent check and environment freeze.
