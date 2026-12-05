# D3 correctness and reproduction

For a concrete row, each Z3 column variable takes the value of its DuckDB
column, and each supported signed literal keeps its exact integer value.
With `BIGINT NOT NULL` columns, comparisons are two-valued and use the same
integer relations in both systems. Induction over `AND`, `OR`, and `NOT`
extends that agreement to every supported `CHECK` and `WHERE`.

The signed BIGINT bounds and all translated `CHECK` constraints form
a constraint `C` that describes the legal rows. After confirming `C` is
satisfiable, `verify()` asks whether `C AND XOR(original, candidate)` has a
solution. If it is unsatisfiable, both queries keep the same row occurrences.
They return the same ordered output columns, so the result preserves duplicates.

To reproduce Experiment A, start from a disposable checkout of evaluation
commit `02a12fbfd18ca42bed1ab5fe642b042fafed424e` with the verifier commit
available locally. Activate a Python 3.13.7 virtual environment and run from
the repository root.

```sh
git archive --format=tar --output=verifier-source.tar 0f932667b5b34d081cb08114f50bf43257f6b2d6 verifier/
tar -xf verifier-source.tar
python -m pip install -r evaluation/requirements.txt
python -B -m unittest discover -s verifier/tests -q
python -B -m evaluation check-verifier --fixtures evaluation/verifier_cases.jsonl --timeout-ms 5000 --output experiment-a.json
```

The recorded run passed all 31 verifier tests. Experiment A exited `0` with
zero discrepancies across 30 full-range checks, 23 bounded checks, 364 row
comparisons, and 8 BIGINT boundary probes. All 19 counterexamples replayed
successfully. [Recorded Experiment A run](https://github.com/Zainnn24/SQL_Simplifier/blob/cc6597aa7fe6fe17744b906f7138357062d667d9/evaluation/EXPERIMENT_A.md#windows-production-reproduction-2026-11-29)
