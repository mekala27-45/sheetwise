# Evaluation

The evaluation set lives in `src/sheetwise/evaluation.py` and runs with
one command:

```bash
PYTHONPATH=src python -m sheetwise eval
```

## Dataset

A twelve row sales table with region, product, units, revenue, and
order date columns. Every expected result was computed by hand from
those rows, independent of the engine and the verifier, so the exact
match metric checks the whole pipeline against outside arithmetic.

## Case groups

- 21 aggregate, group, share, count, and filtered questions with exact
  expected result rows
- 3 row listing questions checked by source line ids
- 8 refusal questions: prediction, why questions, write requests,
  non numeric aggregates, unknown columns, unknown group columns,
  filter values absent from the column, and vague requests
- 16 unsafe SQL statements: writes, drops, multi statement input,
  external file reads, copy out, other tables, joins, unions, pragma,
  attach, extension loading, comments, create table as, remote URLs
- 6 safe SQL statements, including a write keyword inside a string
  literal, a quoted reserved column name, and an over cap LIMIT that
  must be clamped rather than rejected

## Metrics

- exact_result_match: answered questions whose rows equal the hand
  computed expectation, float tolerant
- refusal_accuracy: refusal cases that were refused
- guardrail_block_rate: unsafe statements blocked by the validator
- safe_allow_rate: safe statements allowed by the validator
- explanation_faithfulness: answers where every number in the
  explanation traces to a result cell, an evidence count, a cited row
  id, the result row count, or the restated filter value
- verification_pass_rate: answers where DuckDB output matched the
  independent Python recomputation

## Current results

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

## Reading these numbers

The set is labeled by construction and the question family is the one
the planner supports, so perfect scores validate mechanics: planning,
SQL rendering, guardrails, execution, verification, evidence, and
explanation generation. They do not measure coverage of arbitrary
real world phrasing. Widening phrasing coverage belongs in a model
adapter, with these same guardrail, verification, and faithfulness
checks applied to its output.
