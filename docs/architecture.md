# Architecture

sheetwise turns one spreadsheet file and one question into an auditable
answer. The pipeline is linear, and each stage can refuse with a reason.

```text
CSV or TSV file
  -> ingest        typed table with source line numbers
  -> profile       schema summary for the user and the planner
  -> planner       question to QueryPlan, or refusal
  -> sqlgen        plan to parameterized SQL
  -> guardrails    allowlist validation, row cap, scan cap
  -> engine        hardened DuckDB execution
  -> verify        independent recomputation in plain Python
  -> evidence      contributing rows, sample line numbers, group counts
  -> explanation   sentences built only from result cells and evidence
  -> chart         Vega-Lite style specification for grouped results
  -> audit         hashes, intent, counts, verdict
```

## Modules

- `models.py` data types: Table, Column, profiles, Filter, QueryPlan,
  Evidence, Answer, Refusal
- `ingest.py` CSV and TSV parsing, type inference, null tokens,
  duplicate header repair, ragged row reporting
- `profile.py` per column nulls, cardinality, range, mean, top values
- `planner.py` deterministic question planning with schema grounded
  column resolution and explicit refusals
- `sqlgen.py` plan to SQL with quoted identifiers and bound parameters
- `guardrails.py` read only allowlist validation and cost caps
- `engine.py` DuckDB connection with external access disabled, memory
  and thread caps, one sheet table plus a synthetic row_id column
- `verify.py` second implementation of plan semantics over typed rows
- `evidence.py` row level support, explanation generation, faithfulness
  check
- `chart.py` chart specification for grouped results
- `audit.py` audit store, DuckDB with sqlite3 fallback, hashes only
- `adapter.py` planner interface for external models
- `assistant.py` the ask flow that wires the stages together
- `evaluation.py` labeled cases and metrics
- `cli.py` profile, ask, demo, eval, guard, and audit commands

## Key decisions

The QueryPlan is the trust boundary between language and SQL. The
planner never emits SQL text, and the SQL renderer only uses schema
identifiers plus bound filter values. Rendered SQL still passes the
same guardrail validator as model proposed SQL, so governance does not
depend on which component produced a statement.

Verification recomputes the plan in plain Python, including SQL null
semantics for aggregates and group ordering with nulls last. The two
paths share the plan and the typed data, nothing else. A mismatch is
reported on the answer and in the audit log instead of hidden.

Evidence uses source line numbers as row identity. The header is line
1, so a cited line can be opened in the original file directly. The
engine carries the same identity in a synthetic row_id column, which
keeps row listing results traceable.

The audit store records SHA-256 hashes of the question and SQL, the
intent, columns used, row counts, duration, and verdict. It never
stores question text, filter values, or cell values.

## Failure behavior

- Unsupported, ambiguous, or unsafe questions return a Refusal with a
  reason and are still audit logged
- Guardrail blocks return a Refusal naming the violated rule
- Verification mismatches return the answer with verified set to false
  and the difference described, so callers decide how to proceed
- Missing DuckDB raises a clear install message from the engine;
  ingest, profile, planner, and guardrails work without it
