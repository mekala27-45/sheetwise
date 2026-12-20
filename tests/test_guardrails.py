import unittest

from sheetwise.evaluation import SAFE_SQL, UNSAFE_SQL
from sheetwise.guardrails import check_scan_cost, validate_sql


class GuardrailTest(unittest.TestCase):
    def test_unsafe_sql_blocked(self):
        for sql in UNSAFE_SQL:
            with self.subTest(sql=sql):
                verdict = validate_sql(sql, allowed_tables={"sheet"})
                self.assertFalse(verdict.allowed, sql)
                self.assertTrue(verdict.reason)

    def test_safe_sql_allowed(self):
        for sql in SAFE_SQL:
            with self.subTest(sql=sql):
                verdict = validate_sql(sql, allowed_tables={"sheet"})
                self.assertTrue(verdict.allowed, verdict.reason)

    def test_limit_added_when_missing(self):
        verdict = validate_sql(
            "SELECT region FROM sheet", allowed_tables={"sheet"}, row_cap=50
        )
        self.assertTrue(verdict.allowed)
        self.assertTrue(verdict.sql.endswith("LIMIT 50"))

    def test_limit_clamped_to_cap(self):
        verdict = validate_sql(
            "SELECT region FROM sheet LIMIT 99999",
            allowed_tables={"sheet"},
            row_cap=100,
        )
        self.assertTrue(verdict.allowed)
        self.assertIn("LIMIT 100", verdict.sql)
        self.assertNotIn("99999", verdict.sql)

    def test_write_keyword_inside_literal_is_data(self):
        verdict = validate_sql(
            "SELECT * FROM sheet WHERE note = 'drop table x'",
            allowed_tables={"sheet"},
        )
        self.assertTrue(verdict.allowed, verdict.reason)

    def test_quoted_reserved_column_allowed(self):
        verdict = validate_sql(
            'SELECT "delete" FROM sheet', allowed_tables={"sheet"}
        )
        self.assertTrue(verdict.allowed, verdict.reason)

    def test_window_share_query_allowed(self):
        verdict = validate_sql(
            'SELECT "region", SUM("revenue") * 100.0 / '
            'SUM(SUM("revenue")) OVER () AS "share percent" '
            'FROM "sheet" GROUP BY "region" LIMIT 100',
            allowed_tables={"sheet"},
        )
        self.assertTrue(verdict.allowed, verdict.reason)

    def test_non_select_rejected(self):
        for sql in ("VALUES (1)", "TABLE sheet", ""):
            with self.subTest(sql=sql):
                self.assertFalse(
                    validate_sql(sql, allowed_tables={"sheet"}).allowed
                )

    def test_scan_cost_cap(self):
        self.assertTrue(check_scan_cost(100, scan_cap=1000).allowed)
        blocked = check_scan_cost(1001, scan_cap=1000)
        self.assertFalse(blocked.allowed)
        self.assertIn("exceeds cap", blocked.reason)


if __name__ == "__main__":
    unittest.main()
