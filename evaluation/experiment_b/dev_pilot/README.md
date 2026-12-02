# Development pilot: archived logs and local recheck

This is the 20-task development pilot, repeat 1, covering A2, B3, C1, D1 and E2. It is not the held-out 80-task, three-repeat experiment. The original logs remain in [Alvin's fixed source directory](https://github.com/Zainnn24/SQL_Simplifier/tree/dd54f5e643d908a9854b62c217a7029d661bfcd8/results/team-dev-pilot-terra-v1); the local raw copies retain their original bytes and filenames.

| Fixed input | Commit |
| --- | --- |
| Evaluation and 100-task manifest | `4124a47e95cb8b9246fd345a648d9905b71d64aa` |
| LLM runner | `afb125d91bce30aafa12f6409aed0f1974665a90` |
| Offline production verifier | `846e9f30ef596f9dcafa0d02b3a78748b386e5f4` |
| Original pilot logs | `dd54f5e643d908a9854b62c217a7029d661bfcd8` |
| Pilot configuration | `58ec4a227b0fe46ca38933f350cd5d4b41d89c70` |

The source configuration identifies `gpt-6.1-terra`, reasoning effort `none`, maximum output 256 tokens, a 60-second request timeout, a 5,000-ms solver timeout, a four-call cap and no automatic retries. These are archived declarations. The actual live DuckDB version, verifier commit and verifier fingerprint remain **UNCONFIRMED**. The exact live prompt text is **NOT ARCHIVED**; task/config identities and the fixed manifest are available, but they do not establish a byte-exact live prompt.

The separate offline recheck used Windows Python **3.13.7**, DuckDB **2.0.1**, SQLGlot **30.35.0** and z3-solver **5.4.1.0**, with the actual verifier source fingerprint matching the already published `evaluation/team100/experiment_a_production.json`. It did not regenerate the model answers.

- First-attempt equivalence, first-attempt simplification and final simplification: **20/20** each.
- Predicate nodes: **267 -> 124**, removing **143**. Aggregate reduction is **53.558%** (`143/267`); the mean of the 20 individual percentage reductions is **56.18%**. These are different aggregations.
- Historical model calls: **20**. New model API calls in this preparation round: **0**. The read-only replay helper also blocks network access.
- Historical tokens: **3,437 input**, **413 output**. Recovery is **N/A**, because no first answer was DIFFERENT.

From the execution directory root, use its intended frozen Python to score only the saved development logs:

```powershell
.\.venv\Scripts\python.exe -B -m evaluation score --manifest evaluation/team100/team100.jsonl --logs results/team-dev-pilot-terra-v1 --config evaluation/experiment_b/dev_pilot/config.json --split dev --repeats 1 --expected-tasks-per-repeat 20
```

Repeat the local production comparison without editing the published evidence:

```powershell
.\.venv\Scripts\python.exe -B evaluation/experiment_b/dev_pilot/recheck_pilot.py
```

`recheck_pilot.py` defaults to `evaluation/experiment_b/dev_pilot/verification.json` and `results/team-dev-pilot-terra-v1`; `--evidence PATH` and `--logs DIRECTORY` can select copies, with the same frozen identities and hashes still required. It checks all 20 raw log hashes, fixed manifest/config/A-report bytes, current dependencies and source provenance before comparing actual local `validate_input` and `verify` results to both the saved run and the published recheck. PASS exits 0; any discrepancy exits 1. It disables bytecode writes, filesystem mutation, environment-file reads, model-client imports, networking and child processes. It does not run a batch or rewrite `verification.json`, `score.json` or the production A report.
