"""CSV and TSV ingestion with type inference.

Loading is strict about shape and lenient about content: ragged rows are
skipped and reported by line number instead of silently padded, duplicate
or blank headers are made unique and visible, and each column gets one
inferred type from its non-null cells. Cell values are stored typed
(int, float, bool, date, str, None) so the DuckDB engine and the Python
verifier see exactly the same data.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from pathlib import Path
from typing import Optional, Union

from .models import BOOLEAN, DATE, FLOAT, INTEGER, TEXT, Cell, Column, Table

NULL_TOKENS = {"", "null", "na", "n/a", "none", "nil", "nan"}
TRUE_TOKENS = {"true", "yes"}
FALSE_TOKENS = {"false", "no"}
_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class IngestError(ValueError):
    pass


def load_table(path: Union[str, Path], name: str = "sheet") -> Table:
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    delimiter = _delimiter_for(path, text)
    return parse_table(text, delimiter=delimiter, name=name, source=str(path))


def parse_table(
    text: str, delimiter: str = ",", name: str = "sheet", source: str = ""
) -> Table:
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    raw_rows: list[tuple[int, list[str]]] = []
    for line_number, cells in enumerate(reader, start=1):
        if not cells or all(cell.strip() == "" for cell in cells):
            continue
        raw_rows.append((line_number, cells))
    if not raw_rows:
        raise IngestError("no rows found; a header row is required")

    header_line, header_cells = raw_rows[0]
    headers = _unique_headers(header_cells)
    width = len(headers)

    body: list[tuple[int, list[str]]] = []
    skipped: list[int] = []
    for line_number, cells in raw_rows[1:]:
        if len(cells) != width:
            skipped.append(line_number)
            continue
        body.append((line_number, cells))

    column_types = [
        _infer_type([cells[i] for _, cells in body]) for i in range(width)
    ]
    columns = [Column(name=headers[i], type=column_types[i]) for i in range(width)]
    rows = [
        [_convert(cells[i], column_types[i]) for i in range(width)]
        for _, cells in body
    ]
    return Table(
        name=name,
        columns=columns,
        rows=rows,
        row_ids=[line_number for line_number, _ in body],
        source=source,
        skipped_lines=skipped,
    )


def _delimiter_for(path: Path, text: str) -> str:
    suffix = path.suffix.lower()
    if suffix in (".tsv", ".tab"):
        return "\t"
    if suffix == ".csv":
        return ","
    first_line = text.splitlines()[0] if text.splitlines() else ""
    return "\t" if first_line.count("\t") > first_line.count(",") else ","


def _unique_headers(cells: list[str]) -> list[str]:
    headers: list[str] = []
    seen: dict[str, int] = {}
    for position, cell in enumerate(cells, start=1):
        base = cell.strip() or f"column_{position}"
        count = seen.get(base, 0) + 1
        seen[base] = count
        headers.append(base if count == 1 else f"{base}_{count}")
    return headers


def _is_null(raw: str) -> bool:
    return raw.strip().lower() in NULL_TOKENS


def _cell_kind(raw: str) -> Optional[str]:
    """Type of one non-null cell, or None for null tokens."""
    value = raw.strip()
    if _is_null(value):
        return None
    lowered = value.lower()
    if lowered in TRUE_TOKENS or lowered in FALSE_TOKENS:
        return BOOLEAN
    if _INT_RE.match(value):
        return INTEGER
    if _FLOAT_RE.match(value):
        return FLOAT
    if _DATE_RE.match(value):
        try:
            date.fromisoformat(value)
            return DATE
        except ValueError:
            return TEXT
    return TEXT


def _infer_type(raw_cells: list[str]) -> str:
    kinds = {kind for kind in (_cell_kind(c) for c in raw_cells) if kind}
    if not kinds:
        return TEXT
    if kinds == {INTEGER}:
        return INTEGER
    if kinds <= {INTEGER, FLOAT}:
        return FLOAT
    if len(kinds) == 1:
        return kinds.pop()
    return TEXT


def _convert(raw: str, column_type: str) -> Cell:
    value = raw.strip()
    if _is_null(value):
        return None
    if column_type == INTEGER:
        return int(value)
    if column_type == FLOAT:
        return float(value)
    if column_type == BOOLEAN:
        return value.lower() in TRUE_TOKENS
    if column_type == DATE:
        return date.fromisoformat(value)
    return value
