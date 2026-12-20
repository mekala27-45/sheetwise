"""Read only SQL guardrails: allowlist validation before execution.

Every query, whether rendered from a plan or proposed by a model adapter,
passes through validate_sql before DuckDB sees it. The rules are an
allowlist, not a denylist:

- one statement, starting with SELECT or WITH ... SELECT
- no comments, no statement separators
- only the loaded sheet table may be referenced, no joins, no subqueries
  in FROM, no table functions
- only allowlisted functions may be called
- write, admin, extension, and external access keywords are rejected
- a LIMIT is always present and clamped to the row cap

The engine adds a second layer underneath: DuckDB runs with external
access disabled, so even a validator miss cannot read or write files.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_ROW_CAP = 1000
DEFAULT_SCAN_CAP = 1_000_000

ALLOWED_FUNCTIONS = {
    "count",
    "sum",
    "avg",
    "min",
    "max",
    "median",
    "round",
    "abs",
    "coalesce",
    "nullif",
    "lower",
    "upper",
    "length",
    "cast",
    "extract",
    "date_trunc",
    "year",
    "month",
    "day",
}

# Keywords that never appear in a governed read. Checked against the
# statement with string literals and quoted identifiers blanked out, so a
# column named "order" or a value containing "delete" cannot trip or
# bypass the scan.
BANNED_KEYWORDS = {
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "truncate",
    "copy",
    "attach",
    "detach",
    "pragma",
    "install",
    "load",
    "export",
    "import",
    "call",
    "set",
    "vacuum",
    "analyze",
    "checkpoint",
    "replace",
    "merge",
    "grant",
    "revoke",
    "into",
    "join",
    "union",
    "except",
    "intersect",
}

_STRING_RE = re.compile(r"'(?:[^']|'')*'")
_QUOTED_IDENT_RE = re.compile(r'"(?:[^"]|"")*"')
_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_FUNCTION_CALL_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_LIMIT_RE = re.compile(r"\blimit\s+(\d+)\b", re.IGNORECASE)
_FROM_RE = re.compile(
    r"\bfrom\s+(\"[^\"]+\"|[A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE
)


@dataclass
class GuardrailVerdict:
    allowed: bool
    sql: str  # possibly rewritten with a clamped LIMIT
    reason: str = ""


def validate_sql(
    sql: str,
    allowed_tables: set[str],
    row_cap: int = DEFAULT_ROW_CAP,
) -> GuardrailVerdict:
    statement = sql.strip()
    if not statement:
        return GuardrailVerdict(False, sql, "empty statement")
    if "--" in statement or "/*" in statement:
        return GuardrailVerdict(False, sql, "comments are not allowed")
    if statement.endswith(";"):
        statement = statement[:-1].rstrip()
    if ";" in _blank_literals(statement):
        return GuardrailVerdict(False, sql, "multiple statements are not allowed")

    skeleton = _blank_literals(statement)
    words = [w.lower() for w in _WORD_RE.findall(skeleton)]
    if not words or words[0] not in ("select", "with"):
        return GuardrailVerdict(
            False, sql, "only SELECT queries are allowed"
        )
    if words[0] == "with" and "select" not in words:
        return GuardrailVerdict(False, sql, "WITH must wrap a SELECT")

    banned = sorted(set(words) & BANNED_KEYWORDS)
    if banned:
        return GuardrailVerdict(
            False, sql, f"keyword not allowed: {banned[0]}"
        )

    for function_name in _FUNCTION_CALL_RE.findall(skeleton):
        # OVER (...) is window syntax after an aggregate, not a function.
        if function_name.lower() == "over":
            continue
        if function_name.lower() not in ALLOWED_FUNCTIONS:
            return GuardrailVerdict(
                False, sql, f"function not allowed: {function_name.lower()}"
            )

    from_targets = _FROM_RE.findall(statement)
    if not from_targets:
        return GuardrailVerdict(False, sql, "query must read from the sheet table")
    for target in from_targets:
        name = target.strip('"').lower()
        if name not in {t.lower() for t in allowed_tables}:
            return GuardrailVerdict(
                False, sql, f"table not allowed: {target.strip(chr(34))}"
            )
    if re.search(r"\bfrom\s*\(", skeleton, re.IGNORECASE):
        return GuardrailVerdict(False, sql, "subqueries in FROM are not allowed")

    rewritten = _enforce_limit(statement, row_cap)
    return GuardrailVerdict(True, rewritten, "ok")


def check_scan_cost(rows_scanned: int, scan_cap: int = DEFAULT_SCAN_CAP) -> GuardrailVerdict:
    """Cost guardrail: refuse to scan more rows than the configured cap."""
    if rows_scanned > scan_cap:
        return GuardrailVerdict(
            False,
            "",
            f"scan of {rows_scanned} rows exceeds cap of {scan_cap}",
        )
    return GuardrailVerdict(True, "", "ok")


def _blank_literals(statement: str) -> str:
    """Replace string literals and quoted identifiers with placeholders."""
    without_strings = _STRING_RE.sub("''", statement)
    return _QUOTED_IDENT_RE.sub('""', without_strings)


def _enforce_limit(statement: str, row_cap: int) -> str:
    match = _LIMIT_RE.search(statement)
    if match is None:
        return f"{statement} LIMIT {row_cap}"
    if int(match.group(1)) > row_cap:
        return (
            statement[: match.start(1)]
            + str(row_cap)
            + statement[match.end(1) :]
        )
    return statement
