"""Independent recomputation of a plan in plain Python.

Every DuckDB result is checked against a second implementation of the
same plan over the typed in-memory rows. The two paths share the plan
and the data, nothing else: SQL semantics (null handling in aggregates,
group ordering, limit) are reimplemented here so a rendering or engine
mistake shows up as a verification failure instead of a wrong answer.
"""

from __future__ import annotations

import statistics
from typing import Any, Optional

from .models import (
    INTENT_AGGREGATE,
    INTENT_COUNT_BY,
    INTENT_DISTINCT_COUNT,
    INTENT_GROUP_AGGREGATE,
    INTENT_LIST_ROWS,
    INTENT_ROW_COUNT,
    INTENT_SHARE_BY,
    INTENT_TOP_ROWS,
    Cell,
    QueryPlan,
    Table,
)


def filtered_rows(plan: QueryPlan, table: Table) -> list[tuple[int, list[Cell]]]:
    """(row_id, row) pairs passing the plan filter, in source order."""
    pairs = list(zip(table.row_ids, table.rows))
    if plan.filter is None:
        return pairs
    index = table.column_index(plan.filter.column)
    return [(rid, row) for rid, row in pairs if plan.filter.matches(row[index])]


def recompute(plan: QueryPlan, table: Table) -> list[list[Cell]]:
    pairs = filtered_rows(plan, table)

    if plan.intent == INTENT_ROW_COUNT:
        return [[len(pairs)]]

    if plan.intent == INTENT_DISTINCT_COUNT:
        index = table.column_index(plan.measure)
        distinct = {row[index] for _, row in pairs if row[index] is not None}
        return [[len(distinct)]]

    if plan.intent == INTENT_AGGREGATE:
        index = table.column_index(plan.measure)
        values = [row[index] for _, row in pairs if row[index] is not None]
        return [[_aggregate(plan.aggregate, values)]]

    if plan.intent in (INTENT_GROUP_AGGREGATE, INTENT_COUNT_BY, INTENT_SHARE_BY):
        group_index = table.column_index(plan.group_by)
        groups: dict[Cell, list[list[Cell]]] = {}
        for _, row in pairs:
            groups.setdefault(row[group_index], []).append(row)
        result: list[list[Cell]] = []
        if plan.intent == INTENT_COUNT_BY:
            for key, rows in groups.items():
                result.append([key, len(rows)])
        elif plan.intent == INTENT_GROUP_AGGREGATE:
            measure_index = table.column_index(plan.measure)
            for key, rows in groups.items():
                values = [r[measure_index] for r in rows if r[measure_index] is not None]
                result.append([key, _aggregate(plan.aggregate, values)])
        else:
            measure_index = table.column_index(plan.measure)
            totals = {}
            for key, rows in groups.items():
                values = [r[measure_index] for r in rows if r[measure_index] is not None]
                totals[key] = _aggregate("sum", values)
            grand = sum(v for v in totals.values() if v is not None)
            for key, total in totals.items():
                share = (
                    total * 100.0 / grand
                    if total is not None and grand
                    else None
                )
                result.append([key, total, share])
        result.sort(key=_group_sort_key)
        return result[: plan.limit]

    if plan.intent in (INTENT_TOP_ROWS, INTENT_LIST_ROWS):
        if plan.intent == INTENT_TOP_ROWS:
            measure_index = table.column_index(plan.measure)
            pairs = sorted(
                pairs,
                key=lambda pair: (
                    pair[1][measure_index] is None,
                    _negate(pair[1][measure_index]),
                    pair[0],
                ),
            )
        return [[rid] + list(row) for rid, row in pairs[: plan.limit]]

    raise ValueError(f"unknown intent: {plan.intent}")


def _aggregate(name: str, values: list[Cell]) -> Optional[Cell]:
    if not values:
        return None
    if name == "sum":
        return sum(values)
    if name == "avg":
        return sum(values) / len(values)
    if name == "min":
        return min(values)
    if name == "max":
        return max(values)
    if name == "median":
        return float(statistics.median(values))
    raise ValueError(f"unknown aggregate: {name}")


def _negate(value: Cell) -> Any:
    if value is None:
        return 0
    if isinstance(value, (int, float)):
        return -value
    return value


def _group_sort_key(row: list[Cell]) -> tuple:
    """Aggregate descending nulls last, then group key ascending nulls last."""
    key, measure = row[0], row[1]
    return (
        measure is None,
        -measure if isinstance(measure, (int, float)) else 0,
        key is None,
        _sortable(key),
    )


def _sortable(value: Cell) -> tuple:
    if value is None:
        return (0, "")
    if isinstance(value, bool):
        return (1, float(value))
    if isinstance(value, (int, float)):
        return (1, float(value))
    return (2, str(value))


def compare_rows(
    expected: list[list[Cell]], actual: list[list[Cell]]
) -> tuple[bool, str]:
    if len(expected) != len(actual):
        return False, f"row count differs: recomputed {len(expected)}, engine {len(actual)}"
    for row_number, (expected_row, actual_row) in enumerate(zip(expected, actual)):
        if len(expected_row) != len(actual_row):
            return False, f"row {row_number} width differs"
        for expected_cell, actual_cell in zip(expected_row, actual_row):
            if not _cells_equal(expected_cell, actual_cell):
                return (
                    False,
                    f"row {row_number} differs: recomputed {expected_cell!r}, "
                    f"engine {actual_cell!r}",
                )
    return True, "engine result matches independent recomputation"


def _cells_equal(expected: Cell, actual: Cell) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if isinstance(expected, bool) or isinstance(actual, bool):
            return expected == actual
        tolerance = 1e-9 * max(1.0, abs(expected), abs(actual))
        return abs(expected - actual) <= tolerance
    return expected == actual
