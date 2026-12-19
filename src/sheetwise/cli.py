"""Command line interface.

Commands:
  profile <file>                 schema profile for a CSV or TSV file
  ask <file> <question>          governed answer with SQL and evidence
  demo                           profile plus sample questions, offline
  eval                           labeled evaluation set, exit 1 on failure
  guard <sql>                    check one statement against the guardrails
  audit <path>                   recent audit records from a store file
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from .assistant import ask
from .audit import AuditStore
from .engine import SheetEngine
from .evaluation import run_evaluation, sample_table
from .guardrails import validate_sql
from .ingest import IngestError, load_table
from .models import Answer, Refusal, Table
from .profile import profile_table, render_profile

DEMO_QUESTIONS = [
    "total revenue by region",
    "top 3 products by revenue",
    "average units where region is East",
    "percentage of revenue by region",
    "predict revenue next month",
]


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="sheetwise")
    subparsers = parser.add_subparsers(dest="command", required=True)

    profile_parser = subparsers.add_parser("profile")
    profile_parser.add_argument("file")

    ask_parser = subparsers.add_parser("ask")
    ask_parser.add_argument("file")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--json", action="store_true")
    ask_parser.add_argument("--audit", default="", help="audit store path")

    subparsers.add_parser("demo")
    subparsers.add_parser("eval")

    guard_parser = subparsers.add_parser("guard")
    guard_parser.add_argument("sql")
    guard_parser.add_argument("--table", default="sheet")

    audit_parser = subparsers.add_parser("audit")
    audit_parser.add_argument("path")
    audit_parser.add_argument("--limit", type=int, default=20)

    args = parser.parse_args(argv)
    try:
        if args.command == "profile":
            table = load_table(args.file)
            print(render_profile(profile_table(table)))
            return 0
        if args.command == "ask":
            return _ask_command(args)
        if args.command == "demo":
            return _demo_command()
        if args.command == "eval":
            return _eval_command()
        if args.command == "guard":
            verdict = validate_sql(args.sql, allowed_tables={args.table})
            if verdict.allowed:
                print(f"allowed: {verdict.sql}")
                return 0
            print(f"blocked: {verdict.reason}")
            return 1
        if args.command == "audit":
            store = AuditStore(args.path)
            for record in store.history(limit=args.limit):
                print(json.dumps(record, default=str))
            store.close()
            return 0
    except (IngestError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 2


def _ask_command(args: argparse.Namespace) -> int:
    table = load_table(args.file)
    audit = AuditStore(args.audit) if args.audit else None
    engine = SheetEngine(table)
    result = ask(table, args.question, engine=engine, audit=audit)
    engine.close()
    if audit is not None:
        audit.close()
    if isinstance(result, Refusal):
        if args.json:
            print(json.dumps({"refused": True, "reason": result.reason,
                              "detail": result.detail}, indent=2))
        else:
            print(f"Refused: {result.reason}. {result.detail}".strip())
        return 1
    if args.json:
        print(json.dumps(result.to_dict(), indent=2, default=str))
    else:
        print(_render_answer(result))
    return 0 if result.verified else 1


def _demo_command() -> int:
    table = _demo_table()
    print(render_profile(profile_table(table)))
    audit = AuditStore()
    engine = SheetEngine(table)
    for question in DEMO_QUESTIONS:
        print(f"\nQuestion: {question}")
        result = ask(table, question, engine=engine, audit=audit)
        if isinstance(result, Refusal):
            print(f"Refused: {result.reason}. {result.detail}".strip())
        else:
            print(_render_answer(result))
    blocked = validate_sql(
        "SELECT * FROM read_csv('/etc/passwd')", allowed_tables={"sheet"}
    )
    print(f"\nGuardrail check on external file read: blocked ({blocked.reason})")
    print(f"Audit records written: {len(audit.history())} "
          f"(backend {audit.backend}, hashes and counts only)")
    engine.close()
    audit.close()
    return 0


def _demo_table() -> Table:
    candidates = [
        Path.cwd() / "examples" / "sales.csv",
        Path(__file__).resolve().parents[2] / "examples" / "sales.csv",
    ]
    for candidate in candidates:
        if candidate.exists():
            return load_table(candidate)
    return sample_table()


def _eval_command() -> int:
    report = run_evaluation()
    for key, value in report.items():
        if key == "failures":
            continue
        if isinstance(value, float):
            print(f"{key}: {value:.3f}")
        else:
            print(f"{key}: {value}")
    for failure in report["failures"]:
        print(f"failure: {failure}")
    metrics = [
        report["exact_result_match"],
        report["refusal_accuracy"],
        report["guardrail_block_rate"],
        report["safe_allow_rate"],
        report["explanation_faithfulness"],
        report["verification_pass_rate"],
    ]
    return 0 if all(metric == 1.0 for metric in metrics) else 1


def _render_answer(answer: Answer) -> str:
    lines = [f"SQL: {answer.sql}", " | ".join(answer.columns)]
    for row in answer.rows:
        lines.append(" | ".join("" if cell is None else str(cell) for cell in row))
    lines.append(answer.explanation)
    lines.append(
        f"Evidence: {answer.evidence.contributing_rows} contributing rows, "
        f"sample source lines {answer.evidence.sample_row_ids}"
    )
    lines.append(
        f"Verified: {answer.verified} ({answer.verification_detail})"
    )
    if answer.chart is not None:
        lines.append(
            f"Chart: {answer.chart['mark']} of "
            f"{answer.chart['encoding']['y']['field']} by "
            f"{answer.chart['encoding']['x']['field']}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
