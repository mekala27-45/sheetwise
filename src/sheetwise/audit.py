"""Audit trail store for questions, queries, and verdicts.

Each run records hashes of the question and the SQL, the intent, the
columns used, row counts, the verification verdict, and any refusal
reason. Raw question text, filter values, and cell values are never
stored, so the audit log can be kept without keeping the data. DuckDB
is the store when available; sqlite3 with the same schema is the
fallback, matching the analytics pattern used across these projects.
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Union

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_runs (
    id INTEGER PRIMARY KEY,
    recorded_at VARCHAR,
    question_hash VARCHAR,
    sql_hash VARCHAR,
    intent VARCHAR,
    columns_used VARCHAR,
    rows_scanned INTEGER,
    rows_returned INTEGER,
    verdict VARCHAR,
    refusal_reason VARCHAR,
    duration_ms DOUBLE
)
"""


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class AuditStore:
    def __init__(self, path: Union[str, Path] = ":memory:") -> None:
        self.path = str(path)
        self.backend = "sqlite"
        self._connection = None
        try:
            import duckdb

            self._connection = duckdb.connect(self.path)
            self.backend = "duckdb"
        except ImportError:
            self._connection = sqlite3.connect(self.path)
        self._connection.execute(SCHEMA)
        if self.backend == "sqlite":
            self._connection.commit()

    def record(
        self,
        question: str,
        sql: str = "",
        intent: str = "",
        columns_used: Optional[list[str]] = None,
        rows_scanned: int = 0,
        rows_returned: int = 0,
        verdict: str = "",
        refusal_reason: str = "",
        duration_ms: float = 0.0,
    ) -> None:
        next_id = self._connection.execute(
            "SELECT COALESCE(MAX(id), 0) + 1 FROM audit_runs"
        ).fetchone()[0]
        self._connection.execute(
            "INSERT INTO audit_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                next_id,
                datetime.now(timezone.utc).isoformat(),
                _hash(question),
                _hash(sql) if sql else "",
                intent,
                ",".join(columns_used or []),
                rows_scanned,
                rows_returned,
                verdict,
                refusal_reason,
                duration_ms,
            ],
        )
        if self.backend == "sqlite":
            self._connection.commit()

    def history(self, limit: int = 20) -> list[dict[str, Any]]:
        cursor = self._connection.execute(
            "SELECT id, recorded_at, question_hash, sql_hash, intent, "
            "columns_used, rows_scanned, rows_returned, verdict, "
            "refusal_reason, duration_ms FROM audit_runs "
            "ORDER BY id DESC LIMIT ?",
            [limit],
        )
        names = [description[0] for description in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
