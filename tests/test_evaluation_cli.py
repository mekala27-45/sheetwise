import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path

from sheetwise.cli import main
from sheetwise.evaluation import run_evaluation

HAS_DUCKDB = importlib.util.find_spec("duckdb") is not None
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def run_cli(argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = main(argv)
    return code, buffer.getvalue()


@unittest.skipUnless(HAS_DUCKDB, "duckdb not installed")
class EvaluationTest(unittest.TestCase):
    def test_all_metrics_perfect_on_labeled_set(self):
        report = run_evaluation()
        self.assertEqual(report["failures"], [])
        for metric in (
            "exact_result_match",
            "refusal_accuracy",
            "guardrail_block_rate",
            "safe_allow_rate",
            "explanation_faithfulness",
            "verification_pass_rate",
        ):
            self.assertEqual(report[metric], 1.0, metric)


@unittest.skipUnless(HAS_DUCKDB, "duckdb not installed")
class CliTest(unittest.TestCase):
    def test_eval_command(self):
        code, output = run_cli(["eval"])
        self.assertEqual(code, 0)
        self.assertIn("exact_result_match: 1.000", output)

    def test_demo_command(self):
        code, output = run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("Verified: True", output)
        self.assertIn("Refused: unsupported question", output)
        self.assertIn("blocked", output)

    def test_profile_command(self):
        code, output = run_cli(["profile", str(EXAMPLES / "sales.csv")])
        self.assertEqual(code, 0)
        self.assertIn("24 rows", output)
        self.assertIn("revenue (float)", output)

    def test_ask_command_json(self):
        code, output = run_cli(
            [
                "ask",
                str(EXAMPLES / "sales.csv"),
                "total revenue by region",
                "--json",
            ]
        )
        self.assertEqual(code, 0)
        payload = json.loads(output)
        self.assertTrue(payload["verified"])
        self.assertEqual(payload["rows"][0][0], "West")
        self.assertIn("SUM", payload["sql"])
        self.assertIsNotNone(payload["chart"])

    def test_ask_refusal_exit_code(self):
        code, output = run_cli(
            ["ask", str(EXAMPLES / "sales.csv"), "predict revenue"]
        )
        self.assertEqual(code, 1)
        self.assertIn("Refused", output)

    def test_guard_command(self):
        code, output = run_cli(["guard", "SELECT region FROM sheet"])
        self.assertEqual(code, 0)
        self.assertIn("allowed", output)
        code, output = run_cli(["guard", "DROP TABLE sheet"])
        self.assertEqual(code, 1)
        self.assertIn("blocked", output)


if __name__ == "__main__":
    unittest.main()
