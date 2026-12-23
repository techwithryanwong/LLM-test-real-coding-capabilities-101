import unittest

from chartlab import redraw
from tests import support


def names(spec):
    return [s["name"] for s in spec.get("series") or []]


class RedrawTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = support.client()
        cls.lib = support.charts()

    def test_library_has_200_charts(self):
        self.assertEqual(len(self.lib), 200)

    def test_render_defaults(self):
        spec = redraw.render(self.lib["c014"], self.client)
        self.assertEqual(spec["type"], "line")
        self.assertEqual(names(spec), ["PRFZ", "QUJH", "SILC", "WAFR", "TECF"])

    def test_swap_one_company(self):
        out = redraw.redraw(self.lib["c014"], {"symbols": ["PRFZ", "QUJH", "SILC", "WAFR", "GATE"]}, self.client)
        self.assertEqual(out["status"], "ok", out.get("reason"))
        self.assertEqual(names(out["chart"]), ["PRFZ", "QUJH", "SILC", "WAFR", "GATE"])
        self.assertIn("GATE", out["chart"]["title"])

    def test_add_a_company_to_a_list_chart(self):
        out = redraw.redraw(self.lib["c014"], {"symbols": ["PRFZ", "QUJH", "SILC", "WAFR", "TECF", "NANO"]},
                            self.client)
        self.assertEqual(out["status"], "ok", out.get("reason"))
        self.assertIn("NANO", names(out["chart"]))

    def test_last_two_years(self):
        out = redraw.redraw(self.lib["c014"], {"start": "2024-01-02"}, self.client)
        self.assertEqual(out["status"], "ok", out.get("reason"))
        first = min(s["data"][0][0] for s in out["chart"]["series"])
        self.assertGreaterEqual(first, "2024-01-02")
        self.assertLess(first, "2024-01-15")

    def test_monthly(self):
        out = redraw.redraw(self.lib["c014"], {"freq": "monthly"}, self.client)
        self.assertEqual(out["status"], "ok", out.get("reason"))
        months = [d[:7] for d, _ in out["chart"]["series"][0]["data"]]
        self.assertEqual(len(months), len(set(months)))
        self.assertTrue(out["chart"]["subtitle"].startswith("Monthly"))

    def test_statements_chart_with_another_company(self):
        out = redraw.redraw(self.lib["c117"], {"symbols": ["GARD", "UMBR", "GRMC", "SHLD"]}, self.client)
        self.assertEqual(out["status"], "ok", out.get("reason"))
        self.assertEqual(out["chart"]["type"], "bar")
        self.assertIn("SHLD", out["chart"]["categories"])

    def test_fund_on_a_statements_chart_is_refused(self):
        out = redraw.redraw(self.lib["c117"], {"symbols": ["GARD", "UMBR", "FINF"]}, self.client)
        self.assertEqual(out["status"], "refused")
        self.assertIn("FINF", out["message"])

    def test_one_company_chart(self):
        out = redraw.redraw(self.lib["c181"], {"symbols": ["SKYL"]}, self.client)
        self.assertEqual(out["status"], "ok", out.get("reason"))
        self.assertEqual(len(out["chart"]["series"]), 2)
        out = redraw.redraw(self.lib["c181"], {"symbols": ["SKYL", "PNTH"]}, self.client)
        self.assertEqual(out["status"], "refused")

    def test_saved_chart_is_not_changed(self):
        chart = self.lib["c014"]
        before = (chart.transform, chart.chart, repr(chart.plan))
        redraw.redraw(chart, {"symbols": ["PRFZ", "GATE"], "start": "2022-01-03"}, self.client)
        self.assertEqual(before, (chart.transform, chart.chart, repr(chart.plan)))

    def test_resample_weekly_keeps_last_day_of_each_week(self):
        pts = [("2025-01-06", 1), ("2025-01-07", 2), ("2025-01-10", 3), ("2025-01-13", 4)]
        self.assertEqual(redraw.resample(pts, "weekly"), [("2025-01-10", 3), ("2025-01-13", 4)])


if __name__ == "__main__":
    unittest.main()
