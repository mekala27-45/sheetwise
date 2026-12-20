import unittest
from datetime import date

from sheetwise.chart import build_chart
from sheetwise.evidence import build_evidence, build_explanation, check_faithfulness
from sheetwise.evaluation import sample_table
from sheetwise.models import INTENT_AGGREGATE, INTENT_GROUP_AGGREGATE, QueryPlan
from sheetwise.planner import plan_question


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.table = sample_table()

    def test_aggregate_evidence_counts_contributing_rows(self):
        plan = plan_question("total revenue where region is West", self.table)
        evidence = build_evidence(plan, self.table, [[600.0]])
        self.assertEqual(evidence.contributing_rows, 4)
        self.assertEqual(evidence.sample_row_ids, [2, 3, 8, 12])

    def test_group_evidence_per_group_counts(self):
        plan = plan_question("total revenue by region", self.table)
        rows = [["West", 600.0], ["South", 510.0]]
        evidence = build_evidence(plan, self.table, rows)
        self.assertEqual(evidence.contributing_rows, 6)
        self.assertEqual(
            evidence.group_row_counts, {"West": 4, "South": 2}
        )

    def test_explanation_faithfulness_and_tamper_detection(self):
        plan = plan_question("total revenue by region", self.table)
        rows = [["West", 600.0], ["South", 510.0], ["East", 340.0], ["North", 260.0]]
        evidence = build_evidence(plan, self.table, rows)
        explanation = build_explanation(
            plan, ["region", "sum revenue"], rows, evidence
        )
        self.assertTrue(
            check_faithfulness(explanation, rows, evidence, plan)
        )
        tampered = explanation + " Growth was 42 percent."
        self.assertFalse(
            check_faithfulness(tampered, rows, evidence, plan)
        )


class ChartTest(unittest.TestCase):
    def test_bar_chart_for_grouped_result(self):
        plan = QueryPlan(
            intent=INTENT_GROUP_AGGREGATE,
            measure="revenue",
            aggregate="sum",
            group_by="region",
        )
        chart = build_chart(
            plan, ["region", "sum revenue"], [["West", 600.0], ["East", 340.0]]
        )
        self.assertEqual(chart["mark"], "bar")
        self.assertEqual(chart["encoding"]["y"]["field"], "sum revenue")
        self.assertEqual(len(chart["data"]["values"]), 2)

    def test_line_chart_for_date_groups(self):
        plan = QueryPlan(
            intent=INTENT_GROUP_AGGREGATE,
            measure="revenue",
            aggregate="sum",
            group_by="order_date",
        )
        chart = build_chart(
            plan,
            ["order_date", "sum revenue"],
            [[date(2026, 1, 5), 100.0], [date(2026, 1, 6), 250.0]],
        )
        self.assertEqual(chart["mark"], "line")
        self.assertEqual(chart["data"]["values"][0]["order_date"], "2026-01-05")

    def test_no_chart_for_single_value(self):
        plan = QueryPlan(
            intent=INTENT_AGGREGATE, measure="revenue", aggregate="sum"
        )
        self.assertIsNone(build_chart(plan, ["sum revenue"], [[1710.0]]))


if __name__ == "__main__":
    unittest.main()
