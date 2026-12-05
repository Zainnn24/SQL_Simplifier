# SQL Simplifier

The simplifier uses an LLM to shorten a DuckDB `WHERE` predicate. It accepts a rewrite only if the verifier confirms equivalence under the table constraints and counts fewer predicate nodes.

## 1. Dev Team Info

| Name | Student Number | Email Address |
| --- | --- | --- |
| **Alvin Chang** | 1008109930 | chinhung.chang@mail.utoronto.ca |
| **Zuoyuan Lin** | 1008464939 | zuoyuan.lin@mail.utoronto.ca |
| **Kairui Zhang** | 1007114640 | kairui.zhang@mail.utoronto.ca |

## Run a live simplification

Run these steps from the repository root with Python 3.12 or 3.13.

1. Create a virtual environment.

   ```sh
   python -m venv .venv
   ```

   Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash.

2. Install the verifier and model client dependencies.

   ```sh
   python -m pip install -r verifier/requirements.txt openai==2.8.0 python-dotenv==0.21.0
   ```

3. Create a `.env` file in the repository root with `OPENAI_API_KEY=your_key_here`. Your API key needs access to the example config's `gpt-6.1-terra` model.

4. Run the `E2-01` example.

   ```sh
   python -m LLM_pipeline run --manifest evaluation/team100/team100.jsonl --task E2-01 --config LLM_pipeline/fixtures/team-dev-pilot-terra-v1.json --output runs/e2-live
   ```

   - `--manifest` points to a JSONL file with one SQL task per line.
   - `--task` selects the record whose `task_id` matches, such as `E2-01`. The `run` command requires it even for a one-task file.

5. Open the JSONL trace at the path printed by the command. In the last record, `accepted: true` means `selected_sql` contains the verified simplification. Use a fresh `--output` directory to run the example again.

To simplify your own query, save a record like this in `my-task.jsonl` and pass `--manifest my-task.jsonl --task my-query`.

```json
{"task_id":"my-query","split":"dev","schema_sql":"CREATE TABLE items (x BIGINT NOT NULL)","original_sql":"SELECT x FROM items WHERE x >= 8 AND x >= 3"}
```

## Try the offline demo

Run this with Python alone. The demo uses fixed answers and a stub verifier, and should print `E2-01 ACCEPTED after 2 calls`.

```sh
python -m LLM_pipeline run --manifest LLM_pipeline/fixtures/e2-01.jsonl --task E2-01 --config LLM_pipeline/fixtures/e2-scripted-v1.json --output runs/e2-demo
```

## Benchmark and results

We created 100 SQL simplification tasks across 25 predicate families, with 20 development tasks and 80 held-out test tasks.

- Browse the schemas, original queries, reference rewrites, and sample rows. [Benchmark tasks](evaluation/team100/team100.jsonl)
- See how the tasks are grouped, reviewed, and validated. [Benchmark design](team_plan.md#initial-benchmark-design) and [validation documentation](evaluation/team100/README.md)
- See how the simplifier performed on the held-out tasks and reproduce the scores offline. [Experiment B results](evaluation/experiment_b/formal_run/RESULTS.md)

[Team plan and shared interfaces](team_plan.md)
