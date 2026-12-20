"""End to end ask flow: plan, guard, execute, verify, explain, audit.

This is the one path a question travels. A refusal at any stage is
returned as a Refusal with a reason and still written to the audit log;
an answer always carries its SQL, evidence, verification verdict, and
an explanation built from the result cells.
"""

from __future__ import annotations

from typing import Optional, Union

from .adapter import DeterministicPlanner, PlannerAdapter
from .audit import AuditStore
from .chart import build_chart
from .engine import GuardrailBlocked, SheetEngine
from .evidence import build_evidence, build_explanation
from .models import Answer, Refusal, Table
from .verify import compare_rows, recompute


def ask(
    table: Table,
    question: str,
    engine: Optional[SheetEngine] = None,
    audit: Optional[AuditStore] = None,
    adapter: Optional[PlannerAdapter] = None,
) -> Union[Answer, Refusal]:
    adapter = adapter or DeterministicPlanner()
    engine = engine or SheetEngine(table)

    plan = adapter.plan(question, table)
    if isinstance(plan, Refusal):
        if audit is not None:
            audit.record(
                question,
                verdict="refused",
                refusal_reason=f"{plan.reason}: {plan.detail}".strip(": "),
            )
        return plan

    try:
        sql, columns, rows, duration_ms = engine.execute_plan(plan)
    except GuardrailBlocked as blocked:
        refusal = Refusal("blocked by guardrails", str(blocked))
        if audit is not None:
            audit.record(
                question,
                intent=plan.intent,
                columns_used=plan.columns_used(),
                rows_scanned=table.row_count,
                verdict="blocked",
                refusal_reason=refusal.detail,
            )
        return refusal

    expected = recompute(plan, table)
    verified, detail = compare_rows(expected, rows)
    evidence = build_evidence(plan, table, rows)
    explanation = build_explanation(plan, columns, rows, evidence)
    answer = Answer(
        question=question,
        plan=plan,
        sql=sql,
        columns=columns,
        rows=rows,
        evidence=evidence,
        explanation=explanation,
        verified=verified,
        verification_detail=detail,
        chart=build_chart(plan, columns, rows),
        rows_scanned=table.row_count,
        duration_ms=duration_ms,
    )
    if audit is not None:
        audit.record(
            question,
            sql=sql,
            intent=plan.intent,
            columns_used=plan.columns_used(),
            rows_scanned=table.row_count,
            rows_returned=len(rows),
            verdict="verified" if verified else "verification_failed",
            duration_ms=duration_ms,
        )
    return answer
