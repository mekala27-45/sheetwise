# Trace a number in Sheetwise

Open [the workbook](https://mekala27-45.github.io/sheetwise/) or save the standalone HTML from the docs directory. It includes the repository's sales example. It uses local memory and makes no API calls.

Select **West** under Results. Its seven source records contribute 1,270. Choose F2, change 100 to 115 and select **Apply edit**. West increases to 1,285. Undo restores the original value. **Show only** isolates those seven rows. Enter on a result jumps into the sheet, arrow keys move among cells and Escape returns to the result.

## What runs

- Use Sum, Average, Count rows or % of total. Filter by one column value, group by another and select a result to trace the contributing rows. Use the example questions under Help to see the supported syntax. The controls cover headers with spaces.
- The workbook uses an in-memory grouped reduction over scaled integers. A separate pass sorts the records, reconstructs each group and recomputes with BigInt. It checks ranking, contributing row numbers and rational components before enabling export. Both paths share the parser, plan and input. Verification cannot establish that the question expresses the user's intent.
- Equivalent SQL is a preview for an already typed table with a logical source position named `_row_number`. No user SQL executes here. Use the Python engine in the repository for DuckDB, additional question types and its SQL restrictions.
- The result CSV includes group labels, six-decimal values and contributing row numbers. Formula-like text receives a leading apostrophe. The JSON receipt contains a SHA-256 digest of the input and plan plus aggregate metadata. It omits raw values and labels.

## Limits

Use a UTF-8 CSV or TSV up to 2 MB, 10,000 data rows and 30 distinct nonempty headers. Each cell is limited to 4,096 characters. Quoted fields may contain delimiters or newlines. The header occupies row 1. Hover a cell for the original physical line. Numeric columns require fixed decimals with one to nine integer digits and at most two fractional digits. Mixed columns remain available for counts, grouping and filtering. Shares use the entire filtered total and require nonnegative values with a positive sum. Results are capped at 100 groups. Use the column controls for names outside the simple question grammar.

## Reproduce

Run from the repository root with Node 22 or newer.

```sh
node workbook/build.mjs
node workbook/build.mjs --check
node --test workbook/analysis.test.mjs workbook/browser.test.mjs
```

The hosted Linux runner also checks the packaged file in Chrome at 360 and 1,360 pixels. The workbook keeps edits in the current tab. Reloading clears them.
