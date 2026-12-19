"""Core data types for sheetwise.

A Table is the typed, in-memory form of one spreadsheet file. Every row
keeps the 1-based source line number it came from, so answers can cite
exact rows as evidence. QueryPlan is the governed intermediate form
between a natural language question and SQL: the planner builds a plan,
the guardrail layer validates the SQL rendered from it, the engine runs
it in DuckDB, and the verifier recomputes the same plan in plain Python.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

# Column types sheetwise infers and understands end to end.
INTEGER = "integer"
FLOAT = "float"
BOOLEAN = "boolean"
DATE = "date"
TEXT = "text"

NUMERIC_TYPES = (INTEGER, FLOAT)

# DuckDB column type for each sheetwise type.
DUCKDB_TYPES = {
    INTEGER: "BIGINT",
    FLOAT: "DOUBLE",
    BOOLEAN: "BOOLEAN",
    DATE: "DATE",
    TEXT: "VARCHAR",
}

Cell = Any  # int | float | bool | date | str | None


@dataclass(frozen=True)
class Column:
    name: str
    type: str

    @property
    def numeric(self) -> bool:
        return self.type in NUMERIC_TYPES


@dataclass
class Table:
    """One loaded sheet: typed columns, typed rows, source line numbers."""

    name: str
    columns: list[Column]
    rows: list[list[Cell]]
    row_ids: list[int]  # source line number for each row, header is line 1
    source: str = ""
    skipped_lines: list[int] = field(default_factory=list)

    @property
    def row_count(self) -> int:
        return len(self.rows)

    def column(self, name: str) -> Optional[Column]:
        for col in self.columns:
            if col.name == name:
                return col
        return None

    def column_index(self, name: str) -> int:
        for i, col in enumerate(self.columns):
            if col.name == name:
                return i
        raise KeyError(name)

    def values(self, name: str) -> list[Cell]:
        idx = self.column_index(name)
        return [row[idx] for row in self.rows]


@dataclass
class ColumnProfile:
    name: str
    type: str
    null_count: int
    distinct_count: int
    minimum: Optional[Cell] = None
    maximum: Optional[Cell] = None
    mean: Optional[float] = None
    top_values: list[tuple[Cell, int]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "null_count": self.null_count,
            "distinct_count": self.distinct_count,
            "minimum": _jsonable(self.minimum),
            "maximum": _jsonable(self.maximum),
            "mean": self.mean,
            "top_values": [[_jsonable(v), n] for v, n in self.top_values],
        }


@dataclass
class TableProfile:
    table_name: str
    row_count: int
    columns: list[ColumnProfile]
    skipped_lines: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "table": self.table_name,
            "row_count": self.row_count,
            "skipped_lines": list(self.skipped_lines),
            "columns": [c.to_dict() for c in self.columns],
        }


@dataclass(frozen=True)
class Filter:
    column: str
    operator: str  # one of = != > >= < <=
    value: Cell

    def matches(self, cell: Cell) -> bool:
        if cell is None:
            return False
        try:
            if self.operator == "=":
                return cell == self.value
            if self.operator == "!=":
                return cell != self.value
            if self.operator == ">":
                return cell > self.value
            if self.operator == ">=":
                return cell >= self.value
            if self.operator == "<":
                return cell < self.value
            if self.operator == "<=":
                return cell <= self.value
        except TypeError:
            return False
        return False


# Plan intents. The planner maps a question to exactly one intent or
# refuses; the SQL renderer and the Python recomputation both switch on
# the same intent, which keeps the two execution paths comparable.
INTENT_ROW_COUNT = "row_count"
INTENT_DISTINCT_COUNT = "distinct_count"
INTENT_AGGREGATE = "aggregate"
INTENT_GROUP_AGGREGATE = "group_aggregate"
INTENT_COUNT_BY = "count_by"
INTENT_SHARE_BY = "share_by"
INTENT_TOP_ROWS = "top_rows"
INTENT_LIST_ROWS = "list_rows"

AGGREGATES = ("sum", "avg", "min", "max", "median")


@dataclass
class QueryPlan:
    intent: str
    measure: Optional[str] = None  # column being aggregated
    aggregate: Optional[str] = None  # one of AGGREGATES
    group_by: Optional[str] = None
    filter: Optional[Filter] = None
    limit: int = 100
    order_descending: bool = True

    def columns_used(self) -> list[str]:
        used = []
        for name in (self.measure, self.group_by):
            if name and name not in used:
                used.append(name)
        if self.filter and self.filter.column not in used:
            used.append(self.filter.column)
        return used


@dataclass
class Refusal:
    reason: str
    detail: str = ""


@dataclass
class Evidence:
    """Row level support for an answer.

    contributing_rows counts every source row behind the result.
    sample_row_ids holds up to ten of those source line numbers, and
    group_row_counts breaks the count down per group when grouped.
    """

    contributing_rows: int
    sample_row_ids: list[int] = field(default_factory=list)
    group_row_counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contributing_rows": self.contributing_rows,
            "sample_row_ids": list(self.sample_row_ids),
            "group_row_counts": dict(self.group_row_counts),
        }


@dataclass
class Answer:
    question: str
    plan: QueryPlan
    sql: str
    columns: list[str]
    rows: list[list[Cell]]
    evidence: Evidence
    explanation: str
    verified: bool
    verification_detail: str
    chart: Optional[dict[str, Any]] = None
    rows_scanned: int = 0
    duration_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "intent": self.plan.intent,
            "sql": self.sql,
            "columns": list(self.columns),
            "rows": [[_jsonable(v) for v in row] for row in self.rows],
            "evidence": self.evidence.to_dict(),
            "explanation": self.explanation,
            "verified": self.verified,
            "verification_detail": self.verification_detail,
            "chart": self.chart,
            "rows_scanned": self.rows_scanned,
            "duration_ms": round(self.duration_ms, 3),
        }


def _jsonable(value: Cell) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    return value
