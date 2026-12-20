"""Row level evidence and explanations tied to result cells.

Evidence answers "which source rows stand behind this number" with a
contributing row count, sample source line numbers, and per group row
counts. The explanation is generated only from result cells and
evidence, and check_faithfulness verifies that property mechanically:
every number in the explanation must trace to a result cell, an evidence
count, a cited row id, or the result row count.
"""

from __future__ import annotations

import re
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
    Cell,
    Evidence,
    QueryPlan,
    Table,
)
from .verify import filtered_rows

SAMPLE_LIMIT = 10
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def build_evidence(
    plan: QueryPlan, table: Table, result_rows: list[list[Cell]]
) -> Evidence:
    pairs = filtered_rows(plan, table)

    if plan.intent in (INTENT_TOP_ROWS, INTENT_LIST_ROWS):
        row_ids = [int(row[0]) for row in result_rows]
        return Evidence(
            contributing_rows=len(row_ids),
            sample_row_ids=row_ids[:SAMPLE_LIMIT],
        )

    if plan.intent in (INTENT_GROUP_AGGREGATE, INTENT_COUNT_BY, INTENT_SHARE_BY):
        group_index = table.column_index(plan.group_by)
        returned_keys = {row[0] for row in result_rows}
        group_counts: dict[str, int] = {}
        sample_ids: list[int] = []
        contributing = 0
        for row_id, row in pairs:
            key = row[group_index]
            if key in returned_keys:
                contributing += 1
                label = "(null)" if key is None else str(key)
                group_counts[label] = group_counts.get(label, 0) + 1
                if len(sample_ids) < SAMPLE_LIMIT:
                    sample_ids.append(row_id)
        return Evidence(
            contributing_rows=contributing,
            sample_row_ids=sample_ids,
            group_row_counts=group_counts,
        )

    if plan.intent == INTENT_AGGREGATE:
        measure_index = table.column_index(plan.measure)
        contributing_pairs = [
            (row_id, row) for row_id, row in pairs if row[measure_index] is not None
        ]
    else:  # row count and distinct count stand on every filtered row
        contributing_pairs = pairs
    return Evidence(
        contributing_rows=len(contributing_pairs),
        sample_row_ids=[row_id for row_id, _ in contributing_pairs[:SAMPLE_LIMIT]],
    )


def build_explanation(
    plan: QueryPlan, columns: list[str], rows: list[list[Cell]], evidence: Evidence
) -> str:
    filter_note = ""
    if plan.filter is not None:
        filter_note = (
            f" where {plan.filter.column} {plan.filter.operator} "
            f"{_format(plan.filter.value)}"
        )

    if plan.intent == INTENT_ROW_COUNT:
        return (
            f"The sheet has {_format(rows[0][0])} rows{filter_note}, "
            f"backed by {evidence.contributing_rows} contributing rows."
        )
    if plan.intent == INTENT_DISTINCT_COUNT:
        return (
            f"There are {_format(rows[0][0])} distinct {plan.measure} values"
            f"{filter_note} across {evidence.contributing_rows} contributing rows."
        )
    if plan.intent == INTENT_AGGREGATE:
        return (
            f"The {plan.aggregate} of {plan.measure}{filter_note} is "
            f"{_format(rows[0][0])}, computed from "
            f"{evidence.contributing_rows} contributing rows."
        )
    if plan.intent in (INTENT_GROUP_AGGREGATE, INTENT_COUNT_BY, INTENT_SHARE_BY):
        if not rows:
            return f"No groups matched{filter_note}."
        lead = rows[0]
        lead_count = evidence.group_row_counts.get(
            "(null)" if lead[0] is None else str(lead[0]), 0
        )
        measure_label = (
            "row count"
            if plan.intent == INTENT_COUNT_BY
            else f"{plan.aggregate} {plan.measure}"
        )
        sentence = (
            f"{_format(lead[0])} leads with {measure_label} "
            f"{_format(lead[1])} from {lead_count} rows{filter_note}."
        )
        if plan.intent == INTENT_SHARE_BY and len(lead) > 2:
            sentence += f" That is {_format(lead[2])} percent of the total."
        sentence += (
            f" {len(rows)} groups returned from "
            f"{evidence.contributing_rows} contributing rows."
        )
        return sentence
    # top rows and list rows
    if not rows:
        return f"No rows matched{filter_note}."
    first = rows[0]
    sentence = (
        f"Returned {len(rows)} rows{filter_note}. "
        f"The first is source line {_format(first[0])}."
    )
    if plan.intent == INTENT_TOP_ROWS:
        measure_position = columns.index(plan.measure)
        sentence += (
            f" Its {plan.measure} is {_format(first[measure_position])}, "
            "the highest in the result."
        )
    return sentence


def check_faithfulness(
    explanation: str,
    rows: list[list[Cell]],
    evidence: Evidence,
    plan: QueryPlan | None = None,
) -> bool:
    """True when every number in the explanation traces to the result.

    The filter value counts as traced because the explanation restates
    the filter the user asked for; everything else must come from a
    result cell, an evidence count, a cited row id, or the row count.
    """
    allowed: list[float] = [float(len(rows)), float(evidence.contributing_rows)]
    if plan is not None and plan.filter is not None:
        value = plan.filter.value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            allowed.append(float(value))
    allowed.extend(float(row_id) for row_id in evidence.sample_row_ids)
    allowed.extend(float(count) for count in evidence.group_row_counts.values())
    for row in rows:
        for cell in row:
            if isinstance(cell, (int, float)) and not isinstance(cell, bool):
                allowed.append(float(cell))
    for match in _NUMBER_RE.findall(explanation):
        value = float(match)
        decimals = len(match.split(".")[1]) if "." in match else 0
        tolerance = 0.5 * (10 ** -decimals) + 1e-9
        if not any(abs(value - candidate) <= tolerance for candidate in allowed):
            return False
    return True


def _format(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value)
