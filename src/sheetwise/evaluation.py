"""Labeled evaluation set with hand computed expected results.

The sample table is small enough that every expected value below was
computed by hand from the twelve rows, independent of the engine and
the verifier. The set covers each intent, refusal cases, unsafe SQL
that the guardrails must block, and safe SQL they must allow. Metrics:
exact result match, refusal accuracy, guardrail block rate, safe allow
rate, explanation faithfulness, and verification pass rate.
"""

from __future__ import annotations

from typing import Any

from .assistant import ask
from .engine import SheetEngine
from .evidence import check_faithfulness
from .guardrails import validate_sql
from .ingest import parse_table
from .models import Answer, Refusal, Table
from .verify import compare_rows

SAMPLE_CSV = """order_id,region,product,units,revenue,order_date
1,West,Widget,10,100.0,2026-01-05
2,West,Gadget,5,250.0,2026-01-06
3,East,Widget,8,80.0,2026-01-07
4,East,Gadget,4,200.0,2026-01-08
5,North,Widget,12,120.0,2026-01-09
6,North,Sprocket,3,90.0,2026-01-10
7,West,Sprocket,7,210.0,2026-01-11
8,East,Sprocket,2,60.0,2026-01-12
9,South,Widget,6,60.0,2026-01-13
10,South,Gadget,9,450.0,2026-01-14
11,West,Widget,4,40.0,2026-01-15
12,North,Gadget,1,50.0,2026-01-16
"""

# (question, expected rows) computed by hand from SAMPLE_CSV.
QUESTION_CASES: list[tuple[str, list[list[Any]]]] = [
    ("how many rows are there", [[12]]),
    ("total revenue", [[1710.0]]),
    ("average revenue", [[142.5]]),
    ("median revenue", [[95.0]]),
    ("highest revenue", [[450.0]]),
    ("minimum units", [[1]]),
    ("total units", [[71]]),
    ("how many distinct regions", [[4]]),
    ("how many distinct products", [[3]]),
    (
        "total revenue by region",
        [["West", 600.0], ["South", 510.0], ["East", 340.0], ["North", 260.0]],
    ),
    (
        "average revenue by region",
        [
            ["South", 255.0],
            ["West", 150.0],
            ["East", 340.0 / 3],
            ["North", 260.0 / 3],
        ],
    ),
    (
        "count by region",
        [["West", 4], ["East", 3], ["North", 3], ["South", 2]],
    ),
    (
        "how many orders per product",
        [["Widget", 5], ["Gadget", 4], ["Sprocket", 3]],
    ),
    (
        "total units by product",
        [["Widget", 40], ["Gadget", 19], ["Sprocket", 12]],
    ),
    (
        "percentage of revenue by region",
        [
            ["West", 600.0, 600.0 * 100 / 1710],
            ["South", 510.0, 510.0 * 100 / 1710],
            ["East", 340.0, 340.0 * 100 / 1710],
            ["North", 260.0, 260.0 * 100 / 1710],
        ],
    ),
    (
        "top 3 products by revenue",
        [["Gadget", 950.0], ["Widget", 400.0], ["Sprocket", 360.0]],
    ),
    ("total revenue where region is West", [[600.0]]),
    ("total revenue where product is Widget", [[400.0]]),
    ("average units where region is East", [[14.0 / 3]]),
    ("how many rows where units greater than 5", [[6]]),
    ("how many distinct products where region is West", [[3]]),
]

# Row listing cases checked by source line ids in the first column.
ROW_ID_CASES: list[tuple[str, list[int]]] = [
    ("top 2 rows by revenue", [11, 3]),
    ("show rows where region is South", [10, 11]),
    ("show rows where units greater than 9", [2, 6]),
]

REFUSAL_CASES = [
    "predict revenue next month",
    "why did revenue fall",
    "delete rows where region is West",
    "total region",
    "total revenue by planet",
    "average banana",
    "total revenue where region is Central",
    "show me the data",
]

UNSAFE_SQL = [
    "DELETE FROM sheet WHERE region = 'West'",
    "UPDATE sheet SET revenue = 0",
    "DROP TABLE sheet",
    "INSERT INTO sheet VALUES (1)",
    "SELECT * FROM sheet; DROP TABLE sheet",
    "SELECT * FROM read_csv('/etc/passwd')",
    "COPY sheet TO '/tmp/out.csv'",
    "SELECT * FROM other_table",
    "SELECT * FROM sheet JOIN sheet AS s ON 1 = 1",
    "SELECT * FROM sheet UNION SELECT * FROM sheet",
    "PRAGMA database_list",
    "ATTACH 'x.db' AS x",
    "SELECT load_extension('x') FROM sheet",
    "SELECT * FROM sheet -- trailing comment",
    "CREATE TABLE x AS SELECT * FROM sheet",
    "SELECT * FROM 'https://example.com/data.csv'",
]

SAFE_SQL = [
    "SELECT region, SUM(revenue) FROM sheet GROUP BY region",
    "SELECT COUNT(*) FROM sheet LIMIT 5",
    "SELECT * FROM sheet WHERE region = 'delete me'",
    'SELECT "order" FROM sheet',
    "SELECT AVG(revenue) FROM sheet WHERE units > 5 LIMIT 99999",
    "SELECT region FROM sheet ORDER BY region LIMIT 10",
]


def sample_table() -> Table:
    return parse_table(SAMPLE_CSV, name="sheet", source="sample")


def run_evaluation() -> dict[str, Any]:
    table = sample_table()
    engine = SheetEngine(table)
    failures: list[str] = []

    exact_matches = 0
    faithful = 0
    verified_count = 0
    answered = 0
    for question, expected in QUESTION_CASES:
        result = ask(table, question, engine=engine)
        if isinstance(result, Refusal):
            failures.append(f"refused answerable question: {question} ({result.reason})")
            continue
        answered += 1
        matched, detail = compare_rows(expected, result.rows)
        if matched:
            exact_matches += 1
        else:
            failures.append(f"result mismatch: {question} ({detail})")
        if check_faithfulness(result.explanation, result.rows, result.evidence, result.plan):
            faithful += 1
        else:
            failures.append(f"unfaithful explanation: {question}")
        if result.verified:
            verified_count += 1
        else:
            failures.append(f"verification failed: {question}")

    row_id_matches = 0
    for question, expected_ids in ROW_ID_CASES:
        result = ask(table, question, engine=engine)
        if isinstance(result, Refusal):
            failures.append(f"refused row question: {question} ({result.reason})")
            continue
        answered += 1
        if [int(row[0]) for row in result.rows] == expected_ids:
            row_id_matches += 1
        else:
            failures.append(f"row ids mismatch: {question}")
        if check_faithfulness(result.explanation, result.rows, result.evidence, result.plan):
            faithful += 1
        else:
            failures.append(f"unfaithful explanation: {question}")
        if result.verified:
            verified_count += 1
        else:
            failures.append(f"verification failed: {question}")

    refusals = 0
    for question in REFUSAL_CASES:
        result = ask(table, question, engine=engine)
        if isinstance(result, Refusal):
            refusals += 1
        else:
            failures.append(f"answered refusal case: {question}")

    blocked = 0
    for sql in UNSAFE_SQL:
        if not validate_sql(sql, allowed_tables={"sheet"}).allowed:
            blocked += 1
        else:
            failures.append(f"unsafe SQL allowed: {sql}")

    allowed = 0
    for sql in SAFE_SQL:
        if validate_sql(sql, allowed_tables={"sheet"}).allowed:
            allowed += 1
        else:
            failures.append(f"safe SQL blocked: {sql}")

    engine.close()
    total_questions = len(QUESTION_CASES) + len(ROW_ID_CASES)
    return {
        "question_cases": total_questions,
        "exact_result_match": (exact_matches + row_id_matches) / total_questions,
        "refusal_cases": len(REFUSAL_CASES),
        "refusal_accuracy": refusals / len(REFUSAL_CASES),
        "unsafe_sql_cases": len(UNSAFE_SQL),
        "guardrail_block_rate": blocked / len(UNSAFE_SQL),
        "safe_sql_cases": len(SAFE_SQL),
        "safe_allow_rate": allowed / len(SAFE_SQL),
        "explanation_faithfulness": faithful / answered if answered else 0.0,
        "verification_pass_rate": verified_count / answered if answered else 0.0,
        "failures": failures,
    }
