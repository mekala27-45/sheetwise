"""Schema profiling: types, nulls, cardinality, ranges, top values.

The profile is what a user reads before asking questions, and what the
planner uses to decide whether a question makes sense for a column
(for example, refusing to sum a text column).
"""

from __future__ import annotations

from collections import Counter

from .models import NUMERIC_TYPES, ColumnProfile, Table, TableProfile

TOP_VALUE_LIMIT = 5


def profile_table(table: Table) -> TableProfile:
    profiles = []
    for column in table.columns:
        values = table.values(column.name)
        present = [v for v in values if v is not None]
        counter = Counter(present)
        profile = ColumnProfile(
            name=column.name,
            type=column.type,
            null_count=len(values) - len(present),
            distinct_count=len(counter),
            top_values=sorted(
                counter.items(), key=lambda item: (-item[1], str(item[0]))
            )[:TOP_VALUE_LIMIT],
        )
        if present and column.type != "boolean":
            profile.minimum = min(present)
            profile.maximum = max(present)
        if present and column.type in NUMERIC_TYPES:
            profile.mean = sum(present) / len(present)
        profiles.append(profile)
    return TableProfile(
        table_name=table.name,
        row_count=table.row_count,
        columns=profiles,
        skipped_lines=list(table.skipped_lines),
    )


def render_profile(profile: TableProfile) -> str:
    lines = [f"Table {profile.table_name}: {profile.row_count} rows"]
    if profile.skipped_lines:
        lines.append(
            "Skipped ragged lines: "
            + ", ".join(str(n) for n in profile.skipped_lines)
        )
    for col in profile.columns:
        parts = [
            f"- {col.name} ({col.type})",
            f"nulls {col.null_count}",
            f"distinct {col.distinct_count}",
        ]
        if col.minimum is not None:
            parts.append(f"min {col.minimum}")
            parts.append(f"max {col.maximum}")
        if col.mean is not None:
            parts.append(f"mean {col.mean:.4g}")
        if col.top_values:
            top = ", ".join(f"{value} x{count}" for value, count in col.top_values)
            parts.append(f"top: {top}")
        lines.append(" | ".join(parts))
    return "\n".join(lines)
