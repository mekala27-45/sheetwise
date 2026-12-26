# sheetwise

Spreadsheet analysis assistant in Python with DuckDB. Load a CSV or TSV
file, profile its schema, and ask analytical questions in plain words.
Every answer carries the SQL that ran, row level evidence, an
explanation tied to the result cells, and a verification verdict from
independent recomputation. Unsafe or unsupported questions are refused
with a reason instead of guessed.

Built for analysts and engineers who want spreadsheet answers they can
audit: the query is governed by an allowlist before it runs, the result
is checked by a second implementation, and the audit log keeps hashes
and counts without keeping the data.

[Open the workbook](https://mekala27-45.github.io/sheetwise/) or download [docs/index.html](docs/index.html) for offline use. Click a result to trace it to source cells. Import a CSV, change a value, and compare the recalculated total with an independent check.

The [browser workbook](workbook/README.md) runs a bounded set of questions locally in JavaScript. It shows equivalent SQL for inspection. The Python interface below runs DuckDB.

## Compare an edit

Choose a region and select **Pin results**. Open a contributing cell and increase its revenue by 10. The selected group stays in view even if its rank changes. The comparison shows the change from its pinned value. For a share, the change is in percentage points.

Use **Edit history** to revisit a cell or **Undo edit** to back out the most recent change. The pin covers only the displayed groups. Changing the calculation, grouping, filter or result limit pauses comparison. Opening another sheet clears both the pin and history. They stay in browser memory and are excluded from exports.

## What it does

- CSV and TSV ingestion with type inference, null handling, duplicate
  header repair, and ragged row reporting by source line number
- Schema profiling: types, nulls, cardinality, ranges, means, top values
- Natural language questions mapped to a governed query plan: row
  counts, distinct counts, sum, average, min, max, median, group by,
  count by, percentage share, top N groups, top N rows, filtered lists
- Read only guardrails: single SELECT allowlist validation, function
  allowlist, sheet table only, no joins or external reads, row cap with
  LIMIT clamping, scan cost cap
- DuckDB execution on a hardened connection with external access and
  extension autoloading disabled, memory and thread caps
- Result verification by independent recomputation in plain Python
- Row level evidence: contributing row count, sample source line
  numbers, per group row counts
- Explanations generated only from result cells and evidence, checked
  mechanically for faithfulness
- Chart specifications in Vega-Lite style JSON for grouped results
- Audit trail store with question and SQL hashes, intent, columns used,
  row counts, and verdicts; raw text and cell values are never stored
- Model adapter interface for external planners; proposed SQL still
  passes the same guardrails before execution

## Quick start

Requires Python 3.11 or newer and DuckDB.

```bash
pip install duckdb
PYTHONPATH=src python -m sheetwise demo
PYTHONPATH=src python -m sheetwise eval
PYTHONPATH=src python -m sheetwise profile examples/sales.csv
PYTHONPATH=src python -m sheetwise ask examples/sales.csv "total revenue by region"
PYTHONPATH=src python -m sheetwise ask examples/sales.csv "top 3 products by revenue" --json
PYTHONPATH=src python -m sheetwise guard "SELECT * FROM read_csv('/etc/passwd')"
```

Example answer:

```text
SQL: SELECT "region", SUM("revenue") AS "sum revenue" FROM "sheet" GROUP BY "region" ORDER BY 2 DESC NULLS LAST, 1 ASC NULLS LAST LIMIT 100
region | sum revenue
West | 1270.0
South | 830.0
North | 770.0
East | 650.0
West leads with sum revenue 1270 from 7 rows. 4 groups returned from 24 contributing rows.
Evidence: 24 contributing rows, sample source lines [2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
Verified: True (engine result matches independent recomputation)
Chart: bar of sum revenue by region
```

## Question family

The deterministic planner recognizes counts, aggregates, grouping,
share, top N, and one where filter per question. Column names resolve
against the actual schema, filter values for text columns must exist in
the column, and ambiguous or unsupported questions are refused with a
reason. See `examples/questions.txt` for the shape of supported
questions. A model adapter can cover wider phrasing; governance does
not depend on which planner produced the plan.

## Evaluation

The labeled set in `src/sheetwise/evaluation.py` uses a twelve row
sample table with hand computed expected results, plus refusal cases,
unsafe SQL cases, and safe SQL cases.

```text
question_cases: 24
exact_result_match: 1.000
refusal_cases: 8
refusal_accuracy: 1.000
unsafe_sql_cases: 16
guardrail_block_rate: 1.000
safe_sql_cases: 6
safe_allow_rate: 1.000
explanation_faithfulness: 1.000
verification_pass_rate: 1.000
```

The set is labeled by construction, so these scores validate pipeline
mechanics and guardrail behavior rather than real world question
coverage. Details in `docs/evaluation.md`.

## Architecture

Ingest, profile, planner, SQL rendering, guardrails, DuckDB engine,
verifier, evidence, chart, audit, and command line modules, each with
one job. The plan is the contract between language and SQL, and the
verifier reimplements plan semantics independently. See
`docs/architecture.md` and `docs/guardrails.md`.

## Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

45 tests. Guardrail, planner, ingest, profile, evidence, and chart
tests run without DuckDB; engine, audit, evaluation, and command line
tests use it and skip cleanly when it is absent.

## Limits

- One sheet per question; no joins across files
- One where filter per question in the deterministic planner
- Question phrasing outside the supported family is refused, by design
- Dates are ISO format; other date layouts load as text
- The audit store keeps hashes and counts, so history cannot replay
  the original question text

## Roadmap

- Multi filter questions with and or or composition
- Date grouping by month and quarter
- Excel workbook ingestion with sheet selection
- Comparison questions across two periods with delta explanations

## License

MIT. See `LICENSE`.
