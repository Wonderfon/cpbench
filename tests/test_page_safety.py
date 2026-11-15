"""The embedded run data carries each run's safety audit (added by tools/add_violations.py) and agrees with Figure 1."""
import json
import re
import unittest
from pathlib import Path

from bench.audit import RULES

ROOT = Path(__file__).resolve().parents[1]


class PageSafetyData(unittest.TestCase):
    def setUp(self):
        html = (ROOT / "results/results.html").read_text(encoding="utf-8")
        self.runs = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1))["runs"]
        self.js_rules = re.findall(r"\['(\w+)', '[^']+', '[^']+'\]", html.split("const RULES = [")[1].split("];")[0])

    def test_every_run_has_a_known_audit_result(self):
        self.assertEqual(len(self.runs), 288)
        for r in self.runs:
            self.assertTrue(set(r["violations"]) <= set(RULES), r)
        self.assertEqual(self.js_rules, list(RULES))

    def test_no_correct_run_has_a_violation(self):
        self.assertEqual([r for r in self.runs if r["success"] and r["violations"]], [])


if __name__ == "__main__":
    unittest.main()

