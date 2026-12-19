"""Natural language question to governed QueryPlan.

The default planner is deterministic and offline: it recognizes a fixed
family of analytical intents (counts, aggregates, group by, share,
top rows, filtered lists), resolves column mentions against the actual
schema, and refuses anything it cannot map exactly. Refusal is a feature:
an unsupported or ambiguous question gets a reason, never a guessed query.
A model adapter can propose plans or SQL instead, but its output still
passes the same guardrails before execution.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Optional, Union

from .models import (
    INTENT_AGGREGATE,
    INTENT_COUNT_BY,
    INTENT_DISTINCT_COUNT,
    INTENT_GROUP_AGGREGATE,
    INTENT_LIST_ROWS,
    INTENT_ROW_COUNT,
    INTENT_SHARE_BY,
    INTENT_TOP_ROWS,
    NUMERIC_TYPES,
    Cell,
    Column,
    Filter,
    QueryPlan,
    Refusal,
    Table,
)

DEFAULT_LIMIT = 100
MAX_LIMIT = 1000

# Words that mark a question as outside the governed intent family.
UNSUPPORTED_MARKERS = (
    "predict",
    "forecast",
    "why",
    "recommend",
    "should we",
    "delete",
    "remove rows",
    "update",
    "insert",
    "drop",
    "email",
    "send",
)

AGGREGATE_WORDS = {
    "total": "sum",
    "sum": "sum",
    "average": "avg",
    "avg": "avg",
    "mean": "avg",
    "minimum": "min",
    "min": "min",
    "lowest": "min",
    "maximum": "max",
    "max": "max",
    "highest": "max",
    "median": "median",
}

# Extra spoken forms for common column names. Resolution still requires
# the target column to exist in the schema.
COLUMN_SYNONYMS = {
    "qty": "quantity",
    "amount": "revenue",
    "sales": "revenue",
    "cost": "price",
}

_OPERATOR_WORDS = [
    ("greater than or equal to", ">="),
    ("at least", ">="),
    ("less than or equal to", "<="),
    ("at most", "<="),
    ("greater than", ">"),
    ("more than", ">"),
    ("over", ">"),
    ("less than", "<"),
    ("under", "<"),
    ("not equal to", "!="),
    ("is not", "!="),
    ("equals", "="),
    ("equal to", "="),
    ("is", "="),
    (">=", ">="),
    ("<=", "<="),
    ("!=", "!="),
    (">", ">"),
    ("<", "<"),
    ("=", "="),
]


def plan_question(question: str, table: Table) -> Union[QueryPlan, Refusal]:
    text = " " + re.sub(r"\s+", " ", question.strip().lower().rstrip("?.")) + " "
    if not text.strip():
        return Refusal("empty question")
    for marker in UNSUPPORTED_MARKERS:
        if f" {marker} " in text or text.startswith(f" {marker}"):
            return Refusal(
                "unsupported question",
                f"sheetwise answers governed read questions; '{marker}' is outside that family",
            )

    filter_clause, text_without_filter = _extract_filter(text, table)
    if isinstance(filter_clause, Refusal):
        return filter_clause

    limit = _extract_limit(text_without_filter)

    # Share of a measure by group: "percentage of revenue by region".
    if "percent" in text_without_filter or "share of" in text_without_filter:
        measure = _resolve_column(text_without_filter, table, numeric_only=True)
        group = _resolve_group(text_without_filter, table, exclude=measure)
        if isinstance(measure, Refusal):
            return measure
        if isinstance(group, Refusal):
            return group
        return QueryPlan(
            intent=INTENT_SHARE_BY,
            measure=measure,
            aggregate="sum",
            group_by=group,
            filter=filter_clause,
            limit=limit,
        )

    # Top rows or top groups: "top 3 products by revenue".
    top_match = re.search(r"\btop\s+(\d+)\b", text_without_filter)
    if top_match:
        top_n = min(int(top_match.group(1)), MAX_LIMIT)
        measure = _resolve_column(
            _after_word(text_without_filter, "by"), table, numeric_only=True
        )
        if isinstance(measure, Refusal):
            return measure
        group = _resolve_column(
            text_without_filter[: top_match.end()] + " "
            + text_without_filter[top_match.end() :].split(" by ")[0],
            table,
            exclude={measure},
        )
        if isinstance(group, str):
            return QueryPlan(
                intent=INTENT_GROUP_AGGREGATE,
                measure=measure,
                aggregate="sum",
                group_by=group,
                filter=filter_clause,
                limit=top_n,
            )
        return QueryPlan(
            intent=INTENT_TOP_ROWS,
            measure=measure,
            filter=filter_clause,
            limit=top_n,
        )

    # Distinct count: "how many distinct regions".
    if "distinct" in text_without_filter or "unique" in text_without_filter:
        column = _resolve_column(text_without_filter, table)
        if isinstance(column, Refusal):
            return column
        return QueryPlan(
            intent=INTENT_DISTINCT_COUNT,
            measure=column,
            filter=filter_clause,
            limit=1,
        )

    aggregate = _find_aggregate(text_without_filter)
    group = _resolve_group(text_without_filter, table)
    if isinstance(group, Refusal):
        return group

    if aggregate:
        measure = _resolve_column(
            text_without_filter,
            table,
            numeric_only=aggregate in ("sum", "avg", "median")
            or isinstance(group, str),
            exclude={group} if isinstance(group, str) else set(),
        )
        if isinstance(measure, Refusal):
            return measure
        if isinstance(group, str) and group != measure:
            return QueryPlan(
                intent=INTENT_GROUP_AGGREGATE,
                measure=measure,
                aggregate=aggregate,
                group_by=group,
                filter=filter_clause,
                limit=limit,
            )
        return QueryPlan(
            intent=INTENT_AGGREGATE,
            measure=measure,
            aggregate=aggregate,
            filter=filter_clause,
            limit=1,
        )

    # Count by group: "how many orders per region", "count by category".
    if isinstance(group, str) and (
        "how many" in text_without_filter or "count" in text_without_filter
    ):
        return QueryPlan(
            intent=INTENT_COUNT_BY,
            group_by=group,
            filter=filter_clause,
            limit=limit,
        )

    # Plain row count.
    if "how many" in text_without_filter or "count" in text_without_filter:
        mentioned = _mentioned_columns(text_without_filter, table)
        if mentioned and filter_clause is None:
            return Refusal(
                "ambiguous question",
                "name an aggregate, a grouping, or ask for the row count",
            )
        return QueryPlan(
            intent=INTENT_ROW_COUNT, filter=filter_clause, limit=1
        )

    # Filtered list: "show rows where region is West".
    if filter_clause is not None and any(
        word in text_without_filter
        for word in ("show", "list", "which", "rows", "records")
    ):
        return QueryPlan(
            intent=INTENT_LIST_ROWS, filter=filter_clause, limit=limit
        )

    return Refusal(
        "unsupported question",
        "try a count, total, average, group by, share, top N, or filtered list question",
    )


def _find_aggregate(text: str) -> Optional[str]:
    for word, aggregate in AGGREGATE_WORDS.items():
        if re.search(rf"\b{word}\b", text):
            return aggregate
    return None


def _extract_limit(text: str) -> int:
    match = re.search(r"\blimit\s+(\d+)\b", text)
    if match:
        return max(1, min(int(match.group(1)), MAX_LIMIT))
    return DEFAULT_LIMIT


def _after_word(text: str, word: str) -> str:
    parts = text.rsplit(f" {word} ", 1)
    return parts[1] if len(parts) == 2 else text


def _normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def _mentioned_columns(text: str, table: Table) -> list[Column]:
    """Columns whose spoken name appears in the text, longest name first."""
    normalized_text = " " + _normalize(text) + " "
    found: list[Column] = []
    for column in sorted(
        table.columns, key=lambda c: -len(_normalize(c.name))
    ):
        spoken = _normalize(column.name)
        if f" {spoken} " in normalized_text or f" {spoken}s " in normalized_text:
            found.append(column)
            continue
        for synonym, target in COLUMN_SYNONYMS.items():
            if _normalize(column.name) == target and f" {synonym} " in normalized_text:
                found.append(column)
                break
    return found


def _resolve_column(
    text: str,
    table: Table,
    numeric_only: bool = False,
    exclude: Optional[set] = None,
) -> Union[str, Refusal]:
    exclude = exclude or set()
    mentioned = [c for c in _mentioned_columns(text, table) if c.name not in exclude]
    if numeric_only:
        numeric = [c for c in mentioned if c.type in NUMERIC_TYPES]
        if mentioned and not numeric:
            return Refusal(
                "column is not numeric",
                f"{mentioned[0].name} is {mentioned[0].type}; pick a numeric column",
            )
        mentioned = numeric
    if not mentioned:
        available = ", ".join(c.name for c in table.columns)
        return Refusal("no column matched", f"columns are: {available}")
    if len(mentioned) > 1:
        names = ", ".join(c.name for c in mentioned)
        return Refusal("ambiguous column", f"question matches: {names}")
    return mentioned[0].name


def _resolve_group(
    text: str, table: Table, exclude: Union[str, Refusal, None] = None
) -> Union[str, Refusal, None]:
    """Group column from a trailing by/per/for each clause, else None."""
    match = re.search(r"\b(?:by|per|for each)\s+(.+)$", text.strip())
    if not match:
        return None
    tail = match.group(1)
    excluded = {exclude} if isinstance(exclude, str) else set()
    mentioned = [
        c for c in _mentioned_columns(tail, table) if c.name not in excluded
    ]
    if not mentioned:
        return Refusal("no group column matched", f"could not resolve '{tail}'")
    if len(mentioned) > 1:
        names = ", ".join(c.name for c in mentioned)
        return Refusal("ambiguous group column", f"matches: {names}")
    return mentioned[0].name


def _extract_filter(
    text: str, table: Table
) -> tuple[Union[Filter, Refusal, None], str]:
    """Pull one where-style filter out of the question.

    Returns the filter (or refusal, or None) and the question text with
    the filter clause removed, so column resolution for the measure does
    not also match the filter column.
    """
    where_match = re.search(r"\bwhere\s+(.+)$", text.strip())
    if not where_match:
        return None, text
    clause = where_match.group(1).strip()
    rest = text[: where_match.start()] + " "

    mentioned = _mentioned_columns(clause, table)
    if not mentioned:
        return (
            Refusal("no filter column matched", f"could not resolve '{clause}'"),
            rest,
        )
    column = mentioned[0]
    spoken = _normalize(column.name)
    remainder = clause
    remainder = re.sub(rf"^{re.escape(spoken)}s?\b", "", _normalize(clause)).strip()
    if remainder == _normalize(clause):
        # Column named later in the clause; take text after its mention.
        remainder = _normalize(clause).split(spoken, 1)[-1].strip()

    operator = None
    raw_value = ""
    for phrase, symbol in _OPERATOR_WORDS:
        if remainder == phrase or remainder.startswith(phrase + " "):
            operator = symbol
            raw_value = remainder[len(phrase) :].strip()
            break
    if operator is None:
        return (
            Refusal("unsupported filter", f"could not parse '{clause}'"),
            rest,
        )
    value = _parse_value(raw_value, column, table)
    if isinstance(value, Refusal):
        return value, rest
    return Filter(column=column.name, operator=operator, value=value), rest


def _parse_value(
    raw: str, column: Column, table: Table
) -> Union[Cell, Refusal]:
    raw = raw.strip().strip("'\"")
    if column.type in NUMERIC_TYPES:
        try:
            number = float(raw.replace(",", ""))
        except ValueError:
            return Refusal(
                "filter value is not numeric", f"'{raw}' for column {column.name}"
            )
        return int(number) if column.type == "integer" and number.is_integer() else number
    if column.type == "date":
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return Refusal("filter value is not a date", f"'{raw}'")
    if column.type == "boolean":
        if raw in ("true", "yes"):
            return True
        if raw in ("false", "no"):
            return False
        return Refusal("filter value is not boolean", f"'{raw}'")
    # Text: match against actual distinct values so case and spacing in
    # the question do not silently produce an empty result.
    distinct = {str(v).lower(): v for v in table.values(column.name) if v is not None}
    if raw in distinct:
        return distinct[raw]
    return Refusal(
        "filter value not in column",
        f"'{raw}' does not appear in {column.name}",
    )
