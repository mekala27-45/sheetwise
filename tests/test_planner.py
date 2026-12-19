import unittest

from sheetwise.evaluation import REFUSAL_CASES, sample_table
from sheetwise.models import (
    INTENT_AGGREGATE,
    INTENT_COUNT_BY,
    INTENT_DISTINCT_COUNT,
    INTENT_GROUP_AGGREGATE,
    INTENT_LIST_ROWS,
    INTENT_ROW_COUNT,
    INTENT_SHARE_BY,
    INTENT_TOP_ROWS,
    Refusal,
)
from sheetwise.planner import plan_question


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self.table = sample_table()

    def test_intents(self):
        cases = {
            "how many rows are there": INTENT_ROW_COUNT,
            "how many distinct regions": INTENT_DISTINCT_COUNT,
            "total revenue": INTENT_AGGREGATE,
            "total revenue by region": INTENT_GROUP_AGGREGATE,
            "count by region": INTENT_COUNT_BY,
            "percentage of revenue by region": INTENT_SHARE_BY,
            "top 2 rows by revenue": INTENT_TOP_ROWS,
            "show rows where region is South": INTENT_LIST_ROWS,
        }
        for question, intent in cases.items():
            with self.subTest(question=question):
                plan = plan_question(question, self.table)
                self.assertNotIsInstance(plan, Refusal)
                self.assertEqual(plan.intent, intent)

    def test_filter_operators(self):
        plan = plan_question(
            "total revenue where units at least 5", self.table
        )
        self.assertEqual(plan.filter.operator, ">=")
        self.assertEqual(plan.filter.value, 5)
        plan = plan_question(
            "how many rows where revenue less than 100", self.table
        )
        self.assertEqual(plan.filter.operator, "<")
        self.assertEqual(plan.filter.value, 100.0)

    def test_filter_value_case_insensitive_match(self):
        plan = plan_question("total revenue where region is west", self.table)
        self.assertEqual(plan.filter.value, "West")

    def test_top_groups_vs_top_rows(self):
        grouped = plan_question("top 3 products by revenue", self.table)
        self.assertEqual(grouped.intent, INTENT_GROUP_AGGREGATE)
        self.assertEqual(grouped.group_by, "product")
        self.assertEqual(grouped.limit, 3)
        rows = plan_question("top 3 rows by revenue", self.table)
        self.assertEqual(rows.intent, INTENT_TOP_ROWS)
        self.assertEqual(rows.limit, 3)

    def test_refusals(self):
        for question in REFUSAL_CASES:
            with self.subTest(question=question):
                result = plan_question(question, self.table)
                self.assertIsInstance(result, Refusal)
                self.assertTrue(result.reason)

    def test_ambiguous_measure_refused(self):
        result = plan_question("total revenue units", self.table)
        self.assertIsInstance(result, Refusal)
        self.assertEqual(result.reason, "ambiguous column")

    def test_grouped_text_measure_refused(self):
        result = plan_question("maximum region by product", self.table)
        self.assertIsInstance(result, Refusal)


if __name__ == "__main__":
    unittest.main()
