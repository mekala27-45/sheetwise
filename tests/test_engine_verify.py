import importlib.util
import unittest

from sheetwise.assistant import ask
from sheetwise.audit import AuditStore
from sheetwise.engine import GuardrailBlocked, SheetEngine
from sheetwise.evaluation import sample_table
from sheetwise.models import Answer, Refusal
from sheetwise.verify import compare_rows, recompute
from sheetwise.planner import plan_question

HAS_DUCKDB = importlib.util.find_spec("duckdb") is not None


@unittest.skipUnless(HAS_DUCKDB, "duckdb not installed")
class EngineTest(unittest.TestCase):
    def setUp(self):
        self.table = sample_table()
        self.engine = SheetEngine(self.table)

    def tearDown(self):
        self.engine.close()

    def test_ask_total_by_region_verified_with_evidence(self):
        result = ask(self.table, "total revenue by region", engine=self.engine)
        self.assertIsInstance(result, Answer)
        self.assertTrue(result.verified, result.verification_detail)
        self.assertEqual(result.rows[0], ["West", 600.0])
        self.assertEqual(result.evidence.contributing_rows, 12)
        self.assertEqual(result.evidence.group_row_counts["West"], 4)
        self.assertIn("SUM", result.sql)
        self.assertIsNotNone(result.chart)
        self.assertEqual(result.chart["mark"], "bar")

    def test_ask_refusal_is_returned_not_raised(self):
        result = ask(self.table, "predict revenue", engine=self.engine)
        self.assertIsInstance(result, Refusal)

    def test_engine_blocks_unsafe_sql(self):
        with self.assertRaises(GuardrailBlocked):
            self.engine.execute_sql("DELETE FROM sheet")
        with self.assertRaises(GuardrailBlocked):
            self.engine.execute_sql("SELECT * FROM read_csv('/etc/passwd')")

    def test_engine_connection_disables_external_access(self):
        connection = self.engine._connect()
        with self.assertRaises(Exception):
            connection.execute("SELECT * FROM read_csv('/etc/passwd')")
        with self.assertRaises(Exception):
            connection.execute("COPY sheet TO '/tmp/sheetwise-out.csv'")

    def test_scan_cap_blocks_execution(self):
        capped = SheetEngine(self.table, scan_cap=5)
        result = ask(self.table, "total revenue", engine=capped)
        self.assertIsInstance(result, Refusal)
        self.assertEqual(result.reason, "blocked by guardrails")
        capped.close()

    def test_row_cap_clamps_result(self):
        capped = SheetEngine(self.table, row_cap=2)
        columns, rows, _ = capped.execute_sql(
            "SELECT region FROM sheet LIMIT 100"
        )
        self.assertEqual(len(rows), 2)
        capped.close()

    def test_recompute_matches_engine_for_each_intent(self):
        questions = [
            "how many rows are there",
            "how many distinct regions",
            "median revenue",
            "total revenue by region",
            "count by product",
            "percentage of revenue by region",
            "top 2 rows by revenue",
            "show rows where region is South",
        ]
        for question in questions:
            with self.subTest(question=question):
                plan = plan_question(question, self.table)
                _, _, rows, _ = self.engine.execute_plan(plan)
                matched, detail = compare_rows(
                    recompute(plan, self.table), rows
                )
                self.assertTrue(matched, detail)


@unittest.skipUnless(HAS_DUCKDB, "duckdb not installed")
class AuditTest(unittest.TestCase):
    def test_audit_records_hashes_not_raw_text(self):
        table = sample_table()
        audit = AuditStore()
        engine = SheetEngine(table)
        ask(
            table,
            "total revenue where region is West",
            engine=engine,
            audit=audit,
        )
        ask(table, "predict revenue", engine=engine, audit=audit)
        history = audit.history()
        self.assertEqual(len(history), 2)
        verdicts = {record["verdict"] for record in history}
        self.assertEqual(verdicts, {"verified", "refused"})
        for record in history:
            self.assertEqual(len(record["question_hash"]), 64)
            self.assertNotIn("West", str(record.values()))
            self.assertNotIn("revenue where", str(record.values()))
        engine.close()
        audit.close()


if __name__ == "__main__":
    unittest.main()
