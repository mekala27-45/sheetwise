"""Render a QueryPlan to parameterized DuckDB SQL.

Identifiers always come from the loaded schema and are double quoted.
Filter values are never interpolated; they travel as bound parameters.
The rendered statement still passes through guardrails.validate_sql
before execution, so plan rendering is not a trust boundary.
"""

from __future__ import annotations

from typing import Any

from .models import (
    INTENT_AGGREGATE,
    INTENT_COUNT_BY,
    INTENT_DISTINCT_COUNT,
    INTENT_GROUP_AGGREGATE,
    INTENT_LIST_ROWS,
    INTENT_ROW_COUNT,
    INTENT_SHARE_BY,
    INTENT_TOP_ROWS,
    QueryPlan,
    Table,
)

AGGREGATE_SQL = {
    "sum": "SUM",
    "avg": "AVG",
    "min": "MIN",
    "max": "MAX",
    "median": "MEDIAN",
}


def quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def render_sql(plan: QueryPlan, table: Table) -> tuple[str, list[Any]]:
    params: list[Any] = []
    where = ""
    if plan.filter is not None:
        where = f" WHERE {quote(plan.filter.column)} {plan.filter.operator} ?"
        params.append(plan.filter.value)
    source = f"FROM {quote(table.name)}{where}"

    if plan.intent == INTENT_ROW_COUNT:
        sql = f'SELECT COUNT(*) AS "row count" {source} LIMIT 1'
    elif plan.intent == INTENT_DISTINCT_COUNT:
        sql = (
            f"SELECT COUNT(DISTINCT {quote(plan.measure)}) "
            f'AS "distinct {plan.measure}" {source} LIMIT 1'
        )
    elif plan.intent == INTENT_AGGREGATE:
        function = AGGREGATE_SQL[plan.aggregate]
        sql = (
            f"SELECT {function}({quote(plan.measure)}) "
            f'AS "{plan.aggregate} {plan.measure}" {source} LIMIT 1'
        )
    elif plan.intent == INTENT_GROUP_AGGREGATE:
        function = AGGREGATE_SQL[plan.aggregate]
        sql = (
            f"SELECT {quote(plan.group_by)}, {function}({quote(plan.measure)}) "
            f'AS "{plan.aggregate} {plan.measure}" {source} '
            f"GROUP BY {quote(plan.group_by)} "
            f"ORDER BY 2 DESC NULLS LAST, 1 ASC NULLS LAST LIMIT {plan.limit}"
        )
    elif plan.intent == INTENT_COUNT_BY:
        sql = (
            f'SELECT {quote(plan.group_by)}, COUNT(*) AS "row count" {source} '
            f"GROUP BY {quote(plan.group_by)} "
            f"ORDER BY 2 DESC NULLS LAST, 1 ASC NULLS LAST LIMIT {plan.limit}"
        )
    elif plan.intent == INTENT_SHARE_BY:
        sql = (
            f"SELECT {quote(plan.group_by)}, SUM({quote(plan.measure)}) "
            f'AS "sum {plan.measure}", '
            f"SUM({quote(plan.measure)}) * 100.0 / SUM(SUM({quote(plan.measure)})) "
            f'OVER () AS "share percent" {source} '
            f"GROUP BY {quote(plan.group_by)} "
            f"ORDER BY 2 DESC NULLS LAST, 1 ASC NULLS LAST LIMIT {plan.limit}"
        )
    elif plan.intent in (INTENT_TOP_ROWS, INTENT_LIST_ROWS):
        columns = ", ".join(
            [quote("row_id")] + [quote(c.name) for c in table.columns]
        )
        if plan.intent == INTENT_TOP_ROWS:
            order = f"ORDER BY {quote(plan.measure)} DESC NULLS LAST, {quote('row_id')} ASC"
        else:
            order = f"ORDER BY {quote('row_id')} ASC"
        sql = f"SELECT {columns} {source} {order} LIMIT {plan.limit}"
    else:
        raise ValueError(f"unknown intent: {plan.intent}")
    return sql, params
