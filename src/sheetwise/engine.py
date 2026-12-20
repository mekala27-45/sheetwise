"""DuckDB execution layer with a hardened connection.

The connection disables external access and extension autoloading, caps
memory and threads, and only ever holds the one loaded sheet table plus
a synthetic row_id column carrying source line numbers. Guardrail
validation runs before every execution; the engine settings are the
second layer if a statement ever slipped past the validator.
"""

from __future__ import annotations

import time
from typing import Any, Optional

from .guardrails import DEFAULT_ROW_CAP, DEFAULT_SCAN_CAP, check_scan_cost, validate_sql
from .models import DUCKDB_TYPES, Cell, QueryPlan, Table
from .sqlgen import quote, render_sql


class EngineUnavailable(RuntimeError):
    pass


class GuardrailBlocked(RuntimeError):
    pass


class SheetEngine:
    def __init__(
        self,
        table: Table,
        row_cap: int = DEFAULT_ROW_CAP,
        scan_cap: int = DEFAULT_SCAN_CAP,
    ) -> None:
        self.table = table
        self.row_cap = row_cap
        self.scan_cap = scan_cap
        self._connection = None

    def _connect(self):
        if self._connection is not None:
            return self._connection
        try:
            import duckdb
        except ImportError as error:
            raise EngineUnavailable(
                "duckdb is not installed; install it with: pip install duckdb"
            ) from error
        connection = duckdb.connect(
            config={
                "enable_external_access": "false",
                "autoload_known_extensions": "false",
                "threads": "2",
                "memory_limit": "256MB",
            }
        )
        column_defs = ['"row_id" BIGINT'] + [
            f"{quote(c.name)} {DUCKDB_TYPES[c.type]}" for c in self.table.columns
        ]
        connection.execute(
            f"CREATE TABLE {quote(self.table.name)} ({', '.join(column_defs)})"
        )
        if self.table.rows:
            placeholders = ", ".join("?" * (len(self.table.columns) + 1))
            connection.executemany(
                f"INSERT INTO {quote(self.table.name)} VALUES ({placeholders})",
                [
                    [row_id] + list(row)
                    for row_id, row in zip(self.table.row_ids, self.table.rows)
                ],
            )
        self._connection = connection
        return connection

    def execute_plan(
        self, plan: QueryPlan
    ) -> tuple[str, list[str], list[list[Cell]], float]:
        sql, params = render_sql(plan, self.table)
        columns, rows, duration_ms = self.execute_sql(sql, params)
        return sql, columns, rows, duration_ms

    def execute_sql(
        self, sql: str, params: Optional[list[Any]] = None
    ) -> tuple[list[str], list[list[Cell]], float]:
        """Validate then run one governed statement.

        Raises GuardrailBlocked with the validator reason when the
        statement is outside the allowlist or over the scan cap.
        """
        verdict = validate_sql(
            sql, allowed_tables={self.table.name}, row_cap=self.row_cap
        )
        if not verdict.allowed:
            raise GuardrailBlocked(verdict.reason)
        cost = check_scan_cost(self.table.row_count, self.scan_cap)
        if not cost.allowed:
            raise GuardrailBlocked(cost.reason)
        connection = self._connect()
        started = time.perf_counter()
        cursor = connection.execute(verdict.sql, params or [])
        columns = [description[0] for description in cursor.description]
        rows = [list(row) for row in cursor.fetchall()]
        duration_ms = (time.perf_counter() - started) * 1000.0
        return columns, rows, duration_ms

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
