"""Exercise the shipped inline JS with synthetic report data and Node built-ins."""
import json
import shutil
import subprocess
import unittest

import app
from test_snapshots import synthetic_report


class UITests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Optional JS checks need Node 18+")
    def test_page_behavior(self):
        report = synthetic_report()
        inputs = {"report": app.public_report(report), "demo": app.offline_demo(),
                  "csv": app.records_csv(report)}
        result = subprocess.run(["node", "tests/ui.cjs"], cwd=app.ROOT,
                                input=json.dumps(inputs), capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("UI checks passed", result.stdout)
        print(result.stdout.strip())
