"""sheetwise: spreadsheet analysis with governed queries.

Load a CSV or TSV file, profile its schema, and ask analytical
questions. Every answer carries the SQL that ran, row level evidence,
an explanation tied to the result cells, and a verification verdict
from independent recomputation. Unsafe or unsupported questions are
refused with a reason.
"""

from .assistant import ask
from .ingest import load_table, parse_table
from .models import Answer, QueryPlan, Refusal, Table
from .profile import profile_table

__version__ = "0.1.0"

__all__ = [
    "Answer",
    "QueryPlan",
    "Refusal",
    "Table",
    "ask",
    "load_table",
    "parse_table",
    "profile_table",
    "__version__",
]
