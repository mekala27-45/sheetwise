# Guardrails

Every statement runs through two layers before and during execution.
The design goal is that a hostile or mistaken query cannot write data,
read files, reach the network, or return unbounded results, even when
the SQL comes from a model adapter rather than the built in planner.

## Layer 1: allowlist validation

`guardrails.validate_sql` accepts a statement only when all of these
hold:

- One statement, starting with SELECT or WITH wrapping a SELECT
- No comments and no statement separators
- No write, admin, extension, or set operation keywords: insert,
  update, delete, drop, alter, create, truncate, copy, attach, detach,
  pragma, install, load, export, import, call, set, vacuum, analyze,
  checkpoint, replace, merge, grant, revoke, into, join, union,
  except, intersect
- Every function call is on the allowlist: count, sum, avg, min, max,
  median, round, abs, coalesce, nullif, lower, upper, length, cast,
  extract, date_trunc, year, month, day
- Every FROM target is the loaded sheet table; no other tables, no
  table functions, no subqueries in FROM
- A LIMIT is present and clamped to the row cap, 1000 by default

String literals and quoted identifiers are blanked before keyword and
function scans, so a value containing the word delete is data, and a
column named order or delete stays usable when quoted. The window
clause OVER is treated as syntax after an aggregate, which keeps share
queries working without opening a function hole.

A separate scan cost check refuses execution when the sheet row count
exceeds the scan cap, 1,000,000 rows by default.

## Layer 2: hardened DuckDB connection

The engine connects with external access disabled, extension
autoloading disabled, two threads, and a 256 MB memory limit. With
external access off, DuckDB itself refuses file reads such as
read_csv on local paths and file writes such as COPY TO, independent
of the validator. The connection holds only the sheet table, so there
is no other data to reach.

## What this does not claim

- The validator is a governance control for generated queries, not a
  general SQL firewall for arbitrary user SQL against production data
- Common table expressions referencing their own names are rejected
  because FROM targets must be the sheet table; the planner never
  emits them
- Resource caps bound rows and memory; a pathological expression over
  a small sheet is still bounded by the memory limit and row cap

## Checking a statement by hand

```bash
PYTHONPATH=src python -m sheetwise guard "SELECT region, SUM(revenue) FROM sheet GROUP BY region"
PYTHONPATH=src python -m sheetwise guard "SELECT * FROM read_csv('/etc/passwd')"
```
