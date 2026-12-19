"""Chart specification output.

Grouped results become a Vega-Lite style specification with the result
rows inline, so a front end can render without another query. Category
plus measure is a bar chart, date plus measure is a line chart, and a
share result charts the share. Single value and row list results get no
chart; returning None is deliberate rather than forcing a visual.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from .models import (
    INTENT_COUNT_BY,
    INTENT_GROUP_AGGREGATE,
    INTENT_SHARE_BY,
    Cell,
    QueryPlan,
)

SCHEMA = "https://vega.github.io/schema/vega-lite/v5.json"


def build_chart(
    plan: QueryPlan, columns: list[str], rows: list[list[Cell]]
) -> Optional[dict[str, Any]]:
    if plan.intent not in (INTENT_GROUP_AGGREGATE, INTENT_COUNT_BY, INTENT_SHARE_BY):
        return None
    if not rows or len(columns) < 2:
        return None
    measure_index = 2 if plan.intent == INTENT_SHARE_BY and len(columns) > 2 else 1
    x_is_date = any(isinstance(row[0], date) for row in rows)
    mark = "line" if x_is_date else "bar"
    values = [
        {
            columns[0]: row[0].isoformat() if isinstance(row[0], date) else row[0],
            columns[measure_index]: row[measure_index],
        }
        for row in rows
        if row[measure_index] is not None
    ]
    if not values:
        return None
    return {
        "$schema": SCHEMA,
        "mark": mark,
        "data": {"values": values},
        "encoding": {
            "x": {
                "field": columns[0],
                "type": "temporal" if x_is_date else "nominal",
                "sort": None if x_is_date else "-y",
            },
            "y": {"field": columns[measure_index], "type": "quantitative"},
        },
    }
