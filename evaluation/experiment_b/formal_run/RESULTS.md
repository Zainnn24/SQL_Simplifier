# Formal Experiment B results

The frozen `team-test-terra-v1` experiment contains **80 distinct held-out test tasks, each run three times: 240 runs**, with no development tasks. These are repeated measurements of 80 questions, not 240 unique questions. The original model execution completed all 240 runs and returned exit code 0 without resume. This publication step only reads and checks the saved evidence; it makes **zero new model API calls** and does not rerun the batch.

Log integrity is `COMPLETE` with zero issues and no missing runs. First-answer equivalence and first-answer strict simplification are both **233/240 (97.083%)**. Final strict simplification is **240/240 (100%)**, with all terminal outcomes `ACCEPTED`.

## Frozen protocol and provenance

| Component | Frozen value |
| --- | --- |
| Experiment freeze commit | `6385eaa631c7abcb58a5fb293ec42cd84627a1f2` |
| Evaluation/scorer implementation baseline | `4124a47e95cb8b9246fd345a648d9905b71d64aa` |
| Runner and prompt source | `afb125d91bce30aafa12f6409aed0f1974665a90` |
| Production verifier source | `846e9f30ef596f9dcafa0d02b3a78748b386e5f4` |
| Config | `evaluation/experiment_b/heldout/team-test-terra-v1.json` |
| Config SHA-256 | `c660b49a81c08197949314015e4850fd238af537af715080cf9bb72850ef62c0` |
| Manifest | `evaluation/team100/team100.jsonl` |
| Manifest SHA-256 | `dbdf74076486dd20d925631e0bd1143aa8352334d60e185d51152163801e28fd` |
| Verifier fingerprint | `7e14037aaa1fb80696e9c89f66a9ece287ce60852406bf6e911b187e5d32cf9b` |
| Raw JSONL evidence | `results/team-test-terra-v1/` |
| Model | `gpt-6.1-terra`; reasoning effort `none`; maximum output tokens `256` |
| Prompt and parser | `generic-v1`; `sql-or-single-fence-v1` |
| Budget and timeouts | Four dispatched requests per run; solver `5000 ms`; model `60 s`; no automatic transport retries |

The Windows environment used Python **3.13.7**, OpenAI SDK **2.8.0**, python-dotenv **0.21.0**, DuckDB **2.0.1**, SQLGlot **30.35.0** and z3-solver **5.4.1.0**. The complete 22-distribution lock is `../heldout/requirements.lock.txt`. Model prompts receive the schema and original query with generic instructions; references, sample answers and family-specific derivations remain offline.

The saved offline preflight receipt predates model execution: its `NOT_STARTED`/authentication-not-tested fields describe preparation, not the later completed run. Keep the frozen receipt and config unchanged. `original_audit.json` records the audit of original execution evidence; `verification.json` records independent offline SQL rechecks. Neither should be interpreted as a new model execution.

## Per-repetition measurements

First equivalence counts a valid equivalent first answer even if it is not smaller. First and final strict simplification also require fewer WHERE nodes. Recovery is defined only for runs whose first attempt is checked and classified `DIFFERENT`.

| Repeat | First equivalent | First strict | Final strict | Recovery | Calls | Input tokens | Output tokens | Summed run time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 77/80 | 77/80 | 80/80 | 0/0 (N/A) | 83 | 14,614 | 1,920 | 112.782 |
| 2 | 78/80 | 78/80 | 80/80 | 0/0 (N/A) | 82 | 14,435 | 1,920 | 95.782 |
| 3 | 78/80 | 78/80 | 80/80 | 0/0 (N/A) | 82 | 14,434 | 1,905 | 89.468 |
| All | 233/240 | 233/240 | 240/240 | 0/0 (N/A) | 247 | 43,483 | 5,745 | 298.032 |

All 247 dispatched requests have known input/output token counts. The attempts contain 240 `EQUIVALENT` results and seven `INVALID_CANDIDATE` results; there are no `DIFFERENT`, API-error, incomplete, inconclusive or replay-error outcomes. Each of the seven invalid first answers was followed by an accepted second answer. They are syntax/scope repairs, **not semantic recovery successes**: the recovery denominator remains zero, so recovery is N/A rather than 0% or 100%.

The formal batch used **247 calls / 43,483 input tokens / 5,745 output tokens**. A separate prior model-access check used **one call / 10 input tokens / 6 output tokens** and is excluded from every formal score and table. The archived runner process wall time was **302.111 s**; summed per-run `elapsed_ms` was **298.032 s**. These measure different intervals and must not be substituted for one another.

## Predicate-size reduction

Across accepted runs, original WHERE nodes total **3,093** and selected nodes total **1,639**: **1,454 nodes removed**. Aggregate reduction is `(3093 - 1639) / 3093 = 47.009%`. The mean of the 240 individual percentage reductions is **50.763%**. The first weights runs by original predicate size; the second weights each run equally.

## Category results

These rows sum the three repetitions in `score.json`'s `category_groups`. Each category has four held-out families, four variants per family, and three repetitions: **48 runs**. The mean reduction column is the mean individual accepted-run percentage, not aggregate node reduction. Recovery is 0/0 (N/A) in every category.

| Category | First equivalent | First strict | Final strict | Calls | Nodes removed | Mean reduction |
| --- | --- | --- | --- | --- | --- | --- |
| A | 48/48 | 48/48 | 48/48 | 48 | 275 | 34.642% |
| B | 48/48 | 48/48 | 48/48 | 48 | 186 | 56.006% |
| C | 41/48 | 41/48 | 48/48 | 55 | 270 | 40.762% |
| D | 48/48 | 48/48 | 48/48 | 48 | 489 | 71.801% |
| E | 48/48 | 48/48 | 48/48 | 48 | 234 | 50.605% |

## Family results

These rows sum `family_groups` across repetitions. Each row represents **four distinct tasks x three repetitions = 12 runs**. The five development families A2, B3, C1, D1 and E2 are excluded. Recovery is 0/0 (N/A) in every family.

| Family | First equivalent | First strict | Final strict | Calls | Nodes removed | Mean reduction |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | 12/12 | 12/12 | 12/12 | 12 | 60 | 48.571% |
| A3 | 12/12 | 12/12 | 12/12 | 12 | 72 | 30.725% |
| A4 | 12/12 | 12/12 | 12/12 | 12 | 36 | 25.714% |
| A5 | 12/12 | 12/12 | 12/12 | 12 | 107 | 33.557% |
| B1 | 12/12 | 12/12 | 12/12 | 12 | 48 | 51.948% |
| B2 | 12/12 | 12/12 | 12/12 | 12 | 60 | 61.039% |
| B4 | 12/12 | 12/12 | 12/12 | 12 | 48 | 46.753% |
| B5 | 12/12 | 12/12 | 12/12 | 12 | 30 | 64.286% |
| C2 | 12/12 | 12/12 | 12/12 | 12 | 63 | 39.508% |
| C3 | 9/12 | 9/12 | 12/12 | 15 | 51 | 45.668% |
| C4 | 11/12 | 11/12 | 12/12 | 13 | 96 | 53.544% |
| C5 | 9/12 | 9/12 | 12/12 | 15 | 60 | 24.329% |
| D2 | 12/12 | 12/12 | 12/12 | 12 | 87 | 70.253% |
| D3 | 12/12 | 12/12 | 12/12 | 12 | 87 | 67.163% |
| D4 | 12/12 | 12/12 | 12/12 | 12 | 159 | 77.155% |
| D5 | 12/12 | 12/12 | 12/12 | 12 | 156 | 72.632% |
| E1 | 12/12 | 12/12 | 12/12 | 12 | 51 | 48.093% |
| E3 | 12/12 | 12/12 | 12/12 | 12 | 48 | 44.329% |
| E4 | 12/12 | 12/12 | 12/12 | 12 | 84 | 59.134% |
| E5 | 12/12 | 12/12 | 12/12 | 12 | 51 | 50.863% |

## One recorded scope repair

Task **C3-04**, repeat **1**, run ID **team-test-terra-v1-C3-04-r1**. The original query from the frozen manifest was:

```sql
SELECT row_id FROM windowed_gap WHERE (x >= -3 AND x <= 3) AND (x < 0 OR x > 0)
```

In `results/team-test-terra-v1/team-test-terra-v1-C3-04-r1.jsonl`, attempt 1 returned the complete SQL below:

```sql
SELECT row_id FROM windowed_gap WHERE x BETWEEN -3 AND 3 AND x != 0
```

The verifier returned `INVALID_CANDIDATE` with diagnostic `Unsupported predicate: x BETWEEN -3 AND 3`. The allowed fragment requires comparison operators instead of `BETWEEN`. The actual feedback was:

```text
Unsupported predicate: x BETWEEN -3 AND 3 Return one complete SELECT using the allowed syntax.
```

Attempt 2 returned:

```sql
SELECT row_id FROM windowed_gap WHERE x >= -3 AND x <= 3 AND x != 0;
```

It was `EQUIVALENT`, reducing the original predicate from **15 to 11 nodes**, and the run ended `ACCEPTED` after two calls. Both recorded witness fields are null. This is an unsupported-syntax example, so there is no SAT counterexample row to invent or report. Across all seven invalid first answers, six used `BETWEEN` and one used `NOT IN`.

## Offline reproduction from the repository root

Scoring uses the archived JSONL records and requires only Python 3.13.7 with `evaluation/requirements.txt`. It does not require OpenAI credentials, the SDK, a model call or a production-verifier import. Run this command from the repository root, using that interpreter. The separate output names preserve the published receipt:

```powershell
python -B -m evaluation score --manifest evaluation/team100/team100.jsonl --logs results/team-test-terra-v1 --config evaluation/experiment_b/heldout/team-test-terra-v1.json --split test --repeats 1 2 3 --expected-tasks-per-repeat 80 --output evaluation/experiment_b/formal_run/reproduced_score.json --summary evaluation/experiment_b/formal_run/reproduced_summary.txt
```

Use `score.json` and `summary.txt` in this directory as the published scoring receipt. The earlier execution-directory score used absolute input paths; its metrics, groups and summary agree with the portable repository-relative scoring receipt, while source-path metadata differs. `verify_candidates.py` provides a separate independent SQL check and needs the pinned David verifier source; the Martin checkout does not include that implementation automatically. Use the isolated reconstruction instructions below rather than running a model batch.

This result supports the frozen model/configuration on this reviewed finite benchmark. The three repetitions share the same 80 tasks, and there were no semantic counterexample-recovery cases. It does not establish performance on unseen SQL families or measure semantic repair capability.


## Evidence audit and independent candidate replay

`original_audit.json` records 240 unique scheduled `(task_id, repeat)` pairs, one terminal per run, and exact multiset equality between JSONL attempt/terminal records and the original SQLite journal. The original execution directory remains untouched. Its journal, lock and original absolute-path scoring receipts are not included in this Git archive; the trace files below are byte-identical copies, and the published score is the portable offline recalculation. `log_sha256.json` contains the individual hashes of the 240 unmodified JSONL files. Only JSONL traces are archived under `results/team-test-terra-v1/`.

The independent verifier replay used 80 actual READY preflights and made 247 actual `verify` calls: all 240 EQUIVALENT and seven INVALID_CANDIDATE results matched the recorded verdict, applicable node counts and diagnostic. All 240 selected candidates were strictly smaller; each invalid candidate had the same actual diagnostic and an accepted second attempt. `verification.json` retains each run/attempt comparison and all seven repair cases. No SAT witness was created. `negative_checks.json` confirms that changing a recorded status or node count is detected and localized. The helper also refuses frozen-config output destinations.

The import guard checked all 12 verifier source-file hashes and the published Experiment A provenance. Default Windows Git archive conversion initially produced CRLF source files, which the guard rejected before replay. Re-exporting the pinned Git blobs as raw bytes restored the exact source fingerprint; no log was changed. The reconstruction below explicitly disables `core.autocrlf`; its exported verifier file hashes were checked against the published evidence.

To independently repeat the candidate checks, activate Python 3.13.7 with `evaluation/requirements.txt`, then run the following from the repository root. This creates an isolated worktree, imports only the pinned verifier, and makes no model requests. It does not copy or require `.env`, journal, lock files or a virtual environment from the original execution directory.

```powershell
$ErrorActionPreference = 'Stop'
$OfflinePython = (Get-Command python).Source
$ReplayRoot = Join-Path $env:TEMP ('sql-simplifier-b-verifier-' + [guid]::NewGuid().ToString('N'))
$VerifierArchive = $ReplayRoot + '.tar'
git -c core.autocrlf=false worktree add --detach $ReplayRoot HEAD
if ($LASTEXITCODE -ne 0) { throw 'Cannot create the isolated replay checkout.' }
git -c core.autocrlf=false archive --format=tar -o $VerifierArchive 846e9f30ef596f9dcafa0d02b3a78748b386e5f4 verifier
if ($LASTEXITCODE -ne 0) { throw 'Cannot export the pinned verifier.' }
tar -xf $VerifierArchive -C $ReplayRoot
if ($LASTEXITCODE -ne 0) { throw 'Cannot extract the pinned verifier.' }
Push-Location -LiteralPath $ReplayRoot
try {
    & $OfflinePython -B evaluation/experiment_b/formal_run/verify_candidates.py --output evaluation/experiment_b/formal_run/replayed_verification.json
    if ($LASTEXITCODE -ne 0) { throw 'Independent candidate replay found a mismatch.' }
} finally {
    Pop-Location
}
```

The archive does not include the verifier implementation; its source remains owned by David at the pinned commit. The scoring command above needs only the files in this checkout and the evaluation dependencies, while independent candidate replay additionally imports that exact production source. The replay helper blocks network access, model-client imports and credential-file reads.

## Fresh-checkout acceptance

A new local Git clone populated from the proposed staged Git tree was scored using the repository-root command above and Python 3.13.7 with the evaluation dependencies. It had no `.env`, virtual environment, SQLite journal, runner lock or production verifier implementation. The checkout contains the original verifier planning document, which is not production code and is not used by scoring.

The command exited **0**, with **240/240 terminal runs**, **zero missing runs**, `COMPLETE` and **zero issues**. All three repetition metrics reproduced exactly. The regenerated `reproduced_score.json` and `reproduced_summary.txt` were **byte-identical** to the portable archived `score.json` and `summary.txt`. All **240/240** trace hashes matched both the staged Git blobs and the original execution files. `fresh_reproduction.json` preserves the independent receipt. This archive and validation round made **zero model API calls** and did not start, resume or rerun the held-out batch.

To check the archived per-file trace hashes independently from the repository root:

```powershell
@'
from pathlib import Path
import hashlib
import json
logs = Path('results/team-test-terra-v1')
expected = json.loads(Path('evaluation/experiment_b/formal_run/log_sha256.json').read_bytes())
actual = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in logs.glob('*.jsonl')}
assert len(expected) == len(actual) == 240 and actual == expected
print('PASS: 240/240 original trace SHA-256 values match.')
'@ | python -B -
```

Portable scoring receipt SHA-256: `abd77caa96d3c6d1c6739a1b9a10e46133211bb9636ed018947f170fe4a780e7`. Summary SHA-256: `3db936c134fbbb79d6c8b265ba3dd61a42a48ac04b6c0f20f739980930e2b53f`.
