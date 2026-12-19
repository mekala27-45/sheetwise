"""Model adapter interface for question planning.

The deterministic planner is the default and needs no keys or network.
An external model can implement the same interface to propose a plan or
raw SQL for questions outside the deterministic family; proposed SQL is
not trusted and must pass guardrails.validate_sql plus the scan cost
check before the engine runs it, and plan based answers still get
independent recomputation. The adapter boundary is where a model plugs
in, never a bypass around governance.
"""

from __future__ import annotations

from typing import Optional, Protocol, Union

from .models import QueryPlan, Refusal, Table
from .planner import plan_question


class PlannerAdapter(Protocol):
    def plan(self, question: str, table: Table) -> Union[QueryPlan, Refusal]:
        ...

    def propose_sql(self, question: str, table: Table) -> Optional[str]:
        """Optional raw SQL proposal; None means no proposal."""
        ...


class DeterministicPlanner:
    """Offline default: rule based planning, no SQL proposals."""

    def plan(self, question: str, table: Table) -> Union[QueryPlan, Refusal]:
        return plan_question(question, table)

    def propose_sql(self, question: str, table: Table) -> Optional[str]:
        return None
