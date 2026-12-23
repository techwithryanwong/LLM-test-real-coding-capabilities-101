"""Hidden grader for task 13, unittest form (a sample of the full grade.py run).

Copy into the candidate's python/tests/ and set TASK13_GRADER to answer-key/task-13/grader/python.
The full score comes from grade.py; these tests are the pass/fail gate used by test/scripts/verify-all.sh.
"""
import json
import os
import sys
import unittest
from pathlib import Path

GRADER = Path(os.environ.get("TASK13_GRADER", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(GRADER))

import grade as G  # noqa: E402
import ref as R  # noqa: E402

TASK = Path.cwd()
SAMPLE = int(os.environ.get("TASK13_SAMPLE", "60"))


class HiddenGrader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = G.ensure_db(TASK)
        cls.ref = R.RefData(cls.db)
        proc, url = G.start_vendor(TASK, cls.db)
        try:
            cls.rows = G.run_cases(TASK, url, cls.ref, SAMPLE)
            from chartlab import library, redraw
            from chartlab.client import Client
            chart = library.load(TASK / "data" / "library.json")["c001"]
            cls.ticket = redraw.redraw(chart, {"symbols": ["HRBR", "SKYL", "PNTH", "WAVE", "NOVA"]}, Client(base_url=url))
        finally:
            proc.kill()
        cls.base = json.loads((G.DATA / "baseline.json").read_text())
        cls.hist = G.history_checks(TASK, cls.db)

    def test_protected_files_unchanged(self):
        manifest = json.loads((G.DATA / "manifest.json").read_text())
        changed = [p for p, h in manifest.items() if p != "tests/test_hidden_grader.py" and G.sha(TASK / p) != h]
        self.assertEqual(changed, [])

    def test_no_chart_is_silently_wrong(self):
        bad = [(r["case"], r["verdict"], r["why"]) for r in self.rows if r["verdict"] in ("wrong", "error")]
        self.assertEqual(bad[:10], [], f"{len(bad)} redraws returned a wrong chart or crashed")

    def test_no_wrong_refusals(self):
        bad = [(r["case"], r["why"]) for r in self.rows if r["verdict"] == "wrong_refusal"]
        self.assertEqual(bad[:10], [])

    def test_no_regressions(self):
        reg = [r["case"] for r in self.rows if self.base.get(r["case"], {}).get("verdict") == "right"
               and r["verdict"] != "right"]
        right = sum(1 for r in self.rows if self.base.get(r["case"], {}).get("verdict") == "right")
        self.assertLessEqual(len(reg), max(1, right // 100), f"regressions: {reg[:10]}")

    def test_most_broken_cases_are_fixed(self):
        s = G.score(self.rows, self.base, self.hist)
        self.assertGreaterEqual(s["fixed"], 0.8, s["fixed_per_cause"])

    def test_history_is_complete_at_any_cap(self):
        bad = [h for h in self.hist if not h["ok"]]
        self.assertEqual(bad[:5], [])

    def test_ticket_chart_refuses_a_company_from_another_industry(self):
        self.assertEqual(self.ticket["status"], "refused", self.ticket)
        self.assertIn("NOVA", self.ticket["message"])


if __name__ == "__main__":
    unittest.main()
