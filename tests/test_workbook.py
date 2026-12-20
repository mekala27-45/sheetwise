"""Check the shipped standalone workbook alongside the existing Python engine."""

import os
from pathlib import Path
import shutil
import subprocess
import unittest


class WorkbookTests(unittest.TestCase):
    def test_workbook(self):
        if not shutil.which("node") and os.getenv("GITHUB_ACTIONS") != "true":
            self.skipTest("Node 22 is required to test the optional browser workbook")
        root = Path(__file__).resolve().parents[1]
        subprocess.run(["node", "workbook/build.mjs", "--check"], cwd=root, check=True)
        subprocess.run(
            ["node", "--test", "workbook/analysis.test.mjs", "workbook/browser.test.mjs"],
            cwd=root,
            check=True,
            timeout=120,
        )
