# Verifier lead — deliverables

Your main deliverable is a reusable SQL equivalence checker. A teammate can submit two queries without an LLM or an API key and obtain a verdict or a DuckDB-confirmed counterexample.

| You receive | You deliver | Recipient |
| --- | --- | --- |
| Shared SQL scope and E2 seed | `validate_input`, `verify`, typed result dictionaries and direct-check CLI | LLM and evaluation leads |
| Independent fixtures and discrepancy reports from evaluation | Production `encode_query` interface, translation argument and regression evidence | Evaluation lead |
| Eight seeds, family assignments and shared task format | 32 tasks for D3–D5/E1–E5; review of the LLM lead's 36 tasks | Evaluation lead for integration; LLM lead for review feedback |
| Frozen Experiment B benchmark, configuration and Terra logs | Calcite baseline, paired comparison and reproduction instructions | Evaluation lead and team |

The [team contract](../README.md#4-shared-benchmark-and-experiment-decisions) defines signatures and complete JSON formats. You implement `validate_input`, `verify` and `encode_query`. **Evaluation implements `evaluate_encoded_row`, small-domain enumeration and independent DuckDB comparisons.** Share the encoder used by your checker so evaluation can exercise the production translation.

The five sections below specify what you receive, implement, hand off and demonstrate. E2-01 is the jobs block under `-- E2.` in [the seed file](../data/SQL_Predicate_Family_Examples.sql); use it for the first integration milestone.

## D1. Input validation API

**Receive:** the [supported fragment, size rule and signature](../README.md#42-sql-scope-and-function-signatures), source schemas and original SELECTs from benchmark tasks.

**Implement and export from `verifier`:**

```python
def validate_input(
    schema_sql: str,
    original_sql: str,
    *,
    timeout_ms: int,
) -> ValidationResult:
    ...
```

Parse exactly one CREATE TABLE and one SELECT using SQLGlot's DuckDB dialect. Check declared columns, BIGINT NOT NULL types, every constraint and query clause, an explicit WHERE and the supported ordered column projection. Reject unsupported operations wherever they occur, including inside CHECKs. Build the predicate size and the encoded schema with all signed BIGINT bounds. Ask whether the schema admits a row.

Return READY, INVALID_INPUT, UNSAT_SCHEMA or INCONCLUSIVE using [ValidationResult](../README.md#validationresult). Every result includes status, original_nodes and diagnostic. READY has an integer count and null diagnostic. Keep an always-false original valid when the schema is satisfiable. Apply `timeout_ms` to the schema solver check; do not treat UNKNOWN as UNSAT.

**Hand off:** the callable and result type to LLM for preflight and to evaluation for source/control validation. `verify` reuses these internal checks and remains safe to call without preflight. The LLM lead should not implement SQL validation or schema satisfiability themselves.

**Acceptance:** E2-01 returns READY with 7 nodes; unsupported input returns an actionable diagnostic; contradictory CHECKs return UNSAT_SCHEMA. Include an inconclusive-path test. The pipeline can stop on any non-READY result with zero model calls.

## D2. Equivalence API and direct-check CLI

**Receive:** schema/original SQL from a task, a candidate SELECT from a caller, the configured timeout, and independent labeled pairs from evaluation.

**Implement and export from `verifier`:**

```python
def verify(
    schema_sql: str,
    original_sql: str,
    candidate_sql: str,
    *,
    timeout_ms: int,
) -> CheckResult:
    ...
```

Use [CheckResult and its status rules](../README.md#checkresult). This function checks one candidate per call. It determines equivalence and returns counts; the LLM pipeline applies the strict-size acceptance rule. Original and candidate must share the table, ordered projection, Z3 column symbols and context.

| Step | Implementation | Completion check |
| --- | --- | --- |
| 1. Parse and validate | Reuse D1 validation with the DuckDB dialect. Read exactly one table definition and one SELECT per query. Resolve column names, check types, inspect every clause and permit only the agreed fragment. Validate the original and schema independently of the candidate. Compare the table and the ordered projection of the two queries. | Changing the projection, adding `LIMIT`, adding a second statement, using an unknown column or introducing `IS NULL` produces a diagnostic identifying the offending input. |
| 2. Build the predicate representation and size function | Represent integer terms (declared column or signed integer literal) separately from predicates (Boolean literal, comparison, AND, OR, NOT). Treat a minus attached to an integer literal as part of that literal. Count one per operator, literal or column occurrence. Ignore parentheses, whitespace, the SELECT wrapper and CHECK expressions. Count the submitted tree before any algebraic simplification. | `x >= -2` has 3 nodes, `NOT (x >= -2)` has 4, and `x >= -2 AND x >= -2` has 7. Reject an out-of-range literal. |
| 3. Encode the schema | Use the shared encoding path exposed by D3; allocate one Z3 integer per declared column. Reuse the same symbols for the original, candidate and checks. Add signed BIGINT bounds from −9223372036854775808 through 9223372036854775807 and all declared row-local checks. Call the conjunction `C`. | A contradictory pair of checks returns `UNSAT_SCHEMA`. A satisfiable schema with an always-false original remains a valid task. |
| 4. Encode the predicates | Map each of the six comparisons to its integer relation. Translate TRUE, FALSE, AND, OR and NOT recursively. Parentheses only affect grouping. Keep SQLGlot’s parsed precedence. Reject unsupported nodes wherever they occur, including inside a CHECK. | Show equalities between columns, negative constants, nested NOTs and `a OR (b AND c)` on hand-computed rows. Here `a,b,c` stand for comparisons. |
| 5. Decide equivalence | First check satisfiability of `C`. For a legal schema, ask Z3 for `C AND XOR(P,Q)`. An UNSAT result on this second query gives `EQUIVALENT`. A SAT result supplies a model to replay. Give both solver calls the configured timeout. | At a BIGINT endpoint, `x <= 9223372036854775807` and `TRUE` agree. The same test exposes a missing type bound. An UNKNOWN result stays inconclusive. |
| 6. Replay each SAT model | Materialize all column values as exact integers. In an empty in-memory DuckDB database, create the original schema, insert the single row with bound parameters, evaluate both predicate truth values, then execute both full SELECTs. Check these observations against the Z3 model. | Emit `DIFFERENT` only after a legal insert and confirmed disagreement in the expected direction. Preserve both projected outputs. Failed inserts or mismatches produce `REPLAY_ERROR` with the failing input. |

Reuse the shared production encoding path delivered in D3. A signed negative literal counts once: `x >= -2` has 3 nodes, NOT adds one, and repeating the comparison with AND gives 7. Count the submitted structure before algebraic simplification.

For replay, populate every declared column, including columns not used by a predicate. Insert bound integer parameters into a fresh in-memory DuckDB table with the original schema. Compare the two predicate truth values and full projected outputs against the model. Emit DIFFERENT only after legal insertion and confirmed disagreement; otherwise return REPLAY_ERROR with reproducing details. `witness` has no separate status and is null outside DIFFERENT. A solver's distinguishing row need not match a fixture row exactly.

**Direct-check CLI:** implement `python -m verifier --case case.json`. The case contains schema_sql, original_sql, candidate_sql and timeout_ms as shown in the [E2 request](../README.md#e2-request-and-results). The CLI reads JSON, calls the same `verify(**request)` and prints its JSON result. This is the proposal's direct candidate-checking path without a model call. The LLM pipeline imports the function directly rather than launching this CLI.

**Hand off:** `verify`, CheckResult and the CLI to both leads. Supply the real E2 results so LLM can replace its dummy verifier without changing the repair loop. Full request/result JSON is maintained in the [E2 request and results](../README.md#e2-request-and-results).

**Acceptance:** use original `SELECT row_id FROM jobs WHERE start_day >= 10 AND end_day >= 10` and the jobs schema with `CHECK (start_day <= end_day)`.

| Candidate / schema | Expected result | What the pipeline should see |
| --- | --- | --- |
| `start_day >= 10`, original schema | `EQUIVALENT`, 7 → 3 nodes | Accept the simplification. |
| `end_day >= 10`, original schema | `DIFFERENT`, 7 → 3 | One possible legal row is `(row_id=2, start_day=9, end_day=10)`. Truth values are false/true and projected outputs are `[]` / `[[2]]`. Other legal distinguishing rows are valid. |
| `start_day >= 10`, remove the ordering check | `DIFFERENT`, 7 → 3 | A row with start 10 and end 9 now distinguishes the queries. Keep this as a separate verifier test. |
| Original predicate copied unchanged | `EQUIVALENT`, 7 → 7 | Report equivalence and supply sizes so the caller can request a smaller candidate. |

Also check changed projection, LIMIT, a second statement, an undeclared column, unsupported syntax, BIGINT endpoints and replay failure. A copied original is equivalent but must not be presented as a successful simplification.

## D3. Shared encoder, correctness argument and regression evidence

**Receive:** evaluation's independent pair labels, fixed-row tests and discrepancy reports.

**Implement and export from `verifier`:**

```python
def encode_query(schema_sql: str, query_sql: str) -> EncodedQuery:
    ...
```

Expose the same translator used in D1/D2. The [EncodedQuery contract](../README.md#encodedquery) supplies the column-to-Z3-symbol mapping, schema_constraint, predicate and predicate_nodes. These are Python objects, not a JSON payload. All expressions in a result share the returned integer symbols and context. Validate syntax/types and raise the shared InputError for unsupported input; do not solve schema satisfiability here, so supported contradictory schemas remain available for evaluation.

**Hand off:** this encoder, its result type and InputError to evaluation. Evaluation writes `evaluate_encoded_row()`, fixes concrete row values, calls Z3 to calculate the returned expressions, independently executes SQL in DuckDB and compares observations. You supply the production translation; evaluation supplies the testing tool and reference answers. Both sides preserve the exact SQL, row and configuration when reporting a mismatch.

Write the translation argument alongside implementation: column lookup and signed literals preserve integer values; comparisons preserve truth; induction over AND/OR/NOT preserves predicate truth. Non-null columns give two-valued comparisons. Include the BIGINT bounds and CHECK conjunction. Row-wise agreement with the same ordered projection preserves selected occurrences, including duplicates. Small-domain tests provide implementation evidence; they do not prove all full-width inputs.

Retain a regression for each diagnosed issue. Fix a flipped comparison on its boundary; catch omitted bounds at BIGINT endpoints and omitted CHECKs with the E2 paired tests. Return corrected results and regression evidence to evaluation.

**Acceptance:** evaluation can import encode_query and run its row evaluator without copying your translator or accessing unstable private helpers. Its independent verdict checks, row comparisons and replay tests pass before Experiment B. A discrepancy remains visible until resolved, including its scope and reproducing input.

## D4. Your 32 benchmark tasks and cross-review

**Receive:** D3–D5 and E1–E5 seeds, the [shared task/review formats](../README.md#44-benchmark-review-and-verifier-fixture-formats), and the [family split](../README.md#46-benchmark-split-review-and-integration-milestones).

**Implement:** keep each seed as variant 01 and author three meaningful variants per family. Each needs concrete DDL, original SELECT, a reviewed smaller reference, legal samples and expected projected rows, provenance and an explanation of what mistake the samples expose. For every E task, add the offline **counterexample after removing the CHECK** test: specify the removed CHECK, schema without it, a row satisfying all remaining constraints and both truth values/outputs. Keep that row out of the original-schema sample data and model feedback.

| Family | Variant 02 | Variant 03 | Variant 04 |
| --- | --- | --- | --- |
| D3 · empty integer interval | Put the empty open interval inside an OR with a live branch | Use adjacent negative endpoints inside a negation | Put the impossible branch beside two live alternatives and preserve both |
| D4 · equal columns conflict | Transfer equality through a third column before comparing conflicting values | Put the contradiction under NOT | Put an independent flag around a disjunction containing the contradiction |
| D5 · strict ordering cycle | Reverse the inequalities and move the strict edge | Add a fourth column to the cycle | Place the cycle beside a live branch that permits equality |
| E1 · guaranteed bound | Remove a CHECK-implied upper bound | Remove one guaranteed conjunct and retain two independent ones | Use a guaranteed predicate inside a negation with a surviving condition |
| E2 · order transfers a bound **(dev)** | Transfer an upper bound in the opposite direction | Use a declared strict ordering and distinguish the endpoint | Chain two explicit ordering checks and specify the CHECK removed for the counterexample test |
| E3 · equal columns | Combine equal-column comparisons at a negative endpoint | Substitute across an equality chain | Factor a repeated test expressed through two equal columns |
| E4 · finite domain | Select all except one of four permitted values | Within a finite domain, use disjoint intervals whose complement is one point | Put the finite-domain complement inside a branch controlled by another column |
| E5 · conditional check | Reverse the sign of the amount rule | Use a threshold premise and an inclusive endpoint | Simplify the implied condition in one branch and preserve a separate live branch |

For D3–D5, include a row accepted by each surviving branch; explicitly record an empty expected result when the whole predicate is impossible. Only E2 is a development family for this role.

**Hand off:** 32 task records and review metadata to evaluation. Evaluation reviews your families. Review the LLM lead's 36 tasks and return corrections/approval to that lead and evaluation. Full JSON examples are in the shared [benchmark task records](../README.md#benchmark-task-records) and [review metadata](../README.md#review-metadata).

**Acceptance:** eight families × four reviewed tasks, unique IDs and the correct split; every reference is equivalent and strictly smaller; every E task has a valid counterexample after removing its specified CHECK. Your cross-review of the LLM contribution is complete.

## D5. Rule-based optimizer comparison

Compare one candidate from **Apache Calcite 1.42.0 `RexSimplify` with CHECK predicates** with each archived Terra first answer. Report final strict simplification within four calls as the Terra pipeline result. This is a supplementary analysis of the published Experiment B and uses zero new model API calls.

### Why Calcite and `RexSimplify`

`RexSimplify` works on typed filter expressions. It accepts known row predicates through `RelOptPredicateList`, so the baseline receives the same column types, non-nullability and row-local CHECKs supplied to Terra in the DDL. Its output can be rendered into the original SELECT and scored by the same verifier. The earlier SQLGlot `simplify()` trial used only the WHERE expression. [RexSimplify API](https://calcite.apache.org/javadocAggregate/org/apache/calcite/rex/RexSimplify.html) and [known predicate API](https://calcite.apache.org/javadocAggregate/org/apache/calcite/plan/RelOptPredicateList.html)

The development trial established three controls. Calcite and Terra both reduced B3-01 from 7 to 3 nodes. In a same-column example, Calcite used `CHECK (x >= 5)` to remove `x >= 0` from `x >= 0 AND x < 10`. For E2-01, Calcite kept 7 nodes with the ordering CHECK supplied, while Terra reduced the predicate to 3. Use these controls to validate the adapter and interpret the comparison as evidence about this particular Calcite configuration.

### Frozen inputs and interfaces

Use the 80 `split="test"` records from `evaluation/team100/team100.jsonl` at Martin commit `4622353c7df9e099d20ea1a3943ba3fdc94a6153`. Read `evaluation/experiment_b/heldout/team-test-terra-v1.json`, the 240 JSONL traces under `results/team-test-terra-v1/` and the archived `evaluation/experiment_b/formal_run/score.json`. Use the production verifier from `846e9f30ef596f9dcafa0d02b3a78748b386e5f4` and the frozen `solver_timeout_ms` of `5000`. [Experiment B archive and provenance](https://github.com/Zainnn24/SQL_Simplifier/blob/4622353c7df9e099d20ea1a3943ba3fdc94a6153/evaluation/experiment_b/formal_run/RESULTS.md)

Implement the adapter and comparison in `evaluation/baselines/calcite/`. The task parameter is a [benchmark manifest record](../README.md#benchmark-task-records). Pass `schema_sql` and `original_sql` to the adapter. Use the public `validate_input()` and `verify()` signatures and the existing `ValidationResult` and `CheckResult` dictionaries for scoring. [Verifier signatures](../README.md#42-sql-scope-and-function-signatures) and [result contracts](../README.md#43-result-formats-and-counterexamples)

```python
class CalciteAdapter:
    def simplify(self, schema_sql: str, original_sql: str) -> str:
        ...


def run_calcite_case(
    task: Mapping[str, object],
    adapter: CalciteAdapter,
    *,
    timeout_ms: int,
) -> CalciteRun:
    ...


def compare_with_terra(
    calcite_runs: Sequence[CalciteRun],
    *,
    manifest: Path,
    terra_logs: Path,
    terra_config: Path,
    terra_score: Path,
) -> dict:
    ...
```

`CalciteAdapter.simplify()` returns one complete SELECT. `run_calcite_case()` starts the run timer, calls `validate_input()`, and stops on a non-READY result. For READY, it generates one candidate and calls `verify()` with the original schema and query. A strict success requires `EQUIVALENT` and `candidate_nodes < original_nodes`.

Write one `CalciteRun` JSONL record per scheduled task, including failures. Store measured durations as finite, nonnegative numbers in milliseconds.

| Fields | Contract |
| --- | --- |
| `task_id`, `split` | The manifest identity. |
| `preflight_result` | The complete `ValidationResult` from `validate_input()`. |
| `candidate_sql`, `check_result` | Candidate SQL or null if generation stopped. Preserve the complete `CheckResult` returned by `verify()`, including its witness and diagnostic. Use null for preflight and adapter stops. |
| `accepted`, `diagnostic` | Boolean strict-success flag and an actionable message or null. Record adapter errors here and read verifier diagnostics from `check_result`. |
| `attempt_elapsed_ms`, `elapsed_ms` | Wall time for the candidate attempt through its verdict or adapter error, and wall time from before preflight to the terminal decision. Use null for the attempt time on a preflight stop. |
| `generation_elapsed_ms`, `verification_elapsed_ms` | Wall time around candidate generation and the `verify()` call. Include SQL/Rex conversion and JVM communication in generation. Use null for a stage that did not run. |

### Implementation and evaluation

1. **Translate within the shared fragment.** Bind each declared column to one Rex input index and its `BIGINT NOT NULL` type. Translate signed integer literals exactly and retain Boolean grouping. Convert each CHECK to a known predicate on those same inputs. With non-null integer terms in this fragment, every legal row satisfies each CHECK. Call `simplifyUnknownAsFalse()` once with those known predicates.
2. **Render the candidate.** Expand internal `SEARCH` nodes with `RexUtil.expandSearch()` and render supported comparisons and Boolean operators. Preserve the original table and ordered projection. Emit an explicit `WHERE TRUE` or `WHERE FALSE` for a constant predicate. Pass the rendered candidate to `verify()` for both verdict and node counts. [Calcite expression expansion API](https://calcite.apache.org/javadocAggregate/org/apache/calcite/rex/RexUtil.html)
3. **Freeze on development cases.** On the 20 development tasks, check the SQL-to-Rex-to-SQL round trip before simplification for equivalent predicates, equal node counts, correct column bindings and preserved CHECK grouping. Reproduce the three controls above. Pin Calcite, the JDK, dependencies, adapter code and a JVM warm-up procedure before scoring the test split. Record JVM startup time once and use the warmed JVM for task timings.
4. **Pair the formal results.** Generate one result for every held-out task. Match it by `task_id` to each Terra `(task_id, repeat)` for the frozen `config_id` and test split. Read `outcome`, `check_result` and `elapsed_ms` from `attempt_no=1`. Read the single `run_end` for terminal status, calls, tokens and run time. Reconcile Terra with `evaluation.scorer.score_logs()` using the frozen config, `split="test"`, `repeats=(1, 2, 3)` and `expected_tasks_per_repeat=80`. Require complete integrity and agreement with the archived `score.json` on the first and final counts. Reuse the deterministic Calcite candidate across the three pairings. [Model JSONL record formats](../README.md#jsonl-record-formats)

### Metrics

| Comparison | Reporting rule |
| --- | --- |
| First strict simplification, primary | Count `EQUIVALENT` candidates with fewer WHERE nodes over 80 scheduled tasks. Compare the single Calcite output with each Terra repetition's first attempt. Archive checks should reproduce Terra's 77/80, 78/80 and 78/80 first strict counts. Report Terra's final strict counts from `run_end` alongside these. |
| Equivalence and failures | Count every `EQUIVALENT` candidate, including copies. Retain verifier statuses, adapter failures and missing results in the scheduled denominator. Use DuckDB-confirmed witnesses from `CheckResult` for `DIFFERENT`. |
| Amount of simplification | Count original minus candidate WHERE nodes for each strict success and zero for other outcomes. Over the same 80 tasks, report total nodes removed divided by total original nodes and the mean of the per-task reduction percentages. |
| Paired differences and families | Count both successful, Calcite only, Terra only and neither per repetition. Compare node counts when both succeed. Inspect the 16 held-out E1/E3/E4/E5 tasks for differences that depend on CHECK reasoning. |
| Latency and resources | Report the median and nearest-rank P95 with coverage for first-attempt and end-to-end wall times. Use archived Terra `attempt.elapsed_ms` and `run_end.elapsed_ms` and their Calcite counterparts. Include real Terra calls and input/output tokens, Calcite generation and verification timings, and JVM startup as a separate measurement. |

Terra's first-attempt timer spans the model request, SQL extraction and verification. Its run timer includes preflight and retries. The archived JSONL has a combined attempt time. If the original SQLite journal is available, `response.elapsed_ms` measures through candidate extraction, and `attempt.elapsed_ms - response.elapsed_ms` approximates the verification phase including journal overhead. The archived timings are sufficient for the primary latency comparison. [Frozen runner timing](https://github.com/Zainnn24/SQL_Simplifier/blob/afb125d91bce30aafa12f6409aed0f1974665a90/LLM_pipeline/runner.py#L16)

### Optional DuckDB execution experiment

For selected cases, run the original and verified Calcite and Terra rewrites on the same sufficiently large dataset that satisfies the original schema. Fix the DuckDB version, settings and data across variants. Use the default optimizer, warm up queries and alternate execution order across repeated timings. Report observed execution latency and use `EXPLAIN ANALYZE` to inspect whether the plans differ. Measure SQL execution separately from rewrite latency and predicate node reduction. [DuckDB profiling](https://duckdb.org/docs/2.0/guides/meta/explain_analyze)

**Hand off** the adapter and dependency lock, offline reproduction commands, `calcite_results.jsonl`, and a comparison JSON and summary to evaluation. Include the frozen input hashes and software revisions, the timing boundaries, and paired examples with the original SQL, constraints and verifier results.

**Acceptance** requires 80 accounted Calcite results and 240 matched Terra runs, with a fixed denominator of 80 for each repetition. A fresh checkout can reproduce candidates, verifier verdicts, node counts and the report from the pinned inputs. Treat newly measured durations as observations and reproduce the timing summaries from the saved observations.

### Reproduction

Use the pinned archive and verifier sources above in the integrated checkout. The comparison was exercised with JDK 19.0.1, Gradle 9.8.1 and the pinned evaluation dependencies. Build the worker before measuring any task.

```text
gradle -p evaluation/baselines/calcite/java installDist
python -B -m evaluation.baselines.calcite --split dev --output-dir calcite-dev
python -B -m evaluation.baselines.calcite --split test --output-dir calcite-test
```

The Gradle build uses the dependency lock and can use its offline cache. The evaluation command reads the archived Terra records and reuses one JVM for warm-up and the timed tasks. Use --worker-lib to point to the installDist lib directory when the worker is built in a separate checkout. To reproduce the comparison without another Calcite run, pass the saved calcite_results.jsonl records and the frozen paths to compare_with_terra().
