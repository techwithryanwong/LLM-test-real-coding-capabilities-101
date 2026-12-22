import unittest

from fundcharts import chart as chart_mod
from fundcharts.app import active_share_chart
from fundcharts.source import FilingSource


def points(chart, fund):
    for s in chart["series"]:
        if s["name"] == fund:
            return [(p["date"], p["value"]) for p in s["points"]]
    return None


class HiddenGrader(unittest.TestCase):
    def test_amendment_replaces_the_first_filing(self):
        got = dict(points(active_share_chart(FilingSource(), ["GRWX"], "2024-01-01", "2025-12-31"), "GRWX"))
        self.assertAlmostEqual(got["2024-06-30"], 0.0, places=6)  # amended filing, not 0.3

    def test_all_values(self):
        got = points(active_share_chart(FilingSource(), ["GRWX"], "2023-01-01", "2025-12-31"), "GRWX")
        self.assertEqual(got, [("2023-12-31", 0.5), ("2024-03-31", 0.2), ("2024-06-30", 0.0),
                               ("2024-09-30", 0.7), ("2024-12-31", 0.1), ("2025-03-31", 0.2)])

    def test_range_is_inclusive_and_respected(self):
        got = points(active_share_chart(FilingSource(), ["GRWX"], "2024-06-30", "2024-12-31"), "GRWX")
        self.assertEqual([d for d, _ in got], ["2024-06-30", "2024-09-30", "2024-12-31"])

    def test_fund_without_history_in_range_gets_a_note(self):
        chart = active_share_chart(FilingSource(), ["GRWX", "NOFX"], "2024-01-01", "2025-12-31")
        self.assertIsNone(points(chart, "NOFX"))
        self.assertTrue(any(n.startswith("NOFX") for n in chart["notes"]))
        self.assertIsNotNone(points(chart, "GRWX"))

    def test_single_period_still_needs_two_points(self):
        self.assertEqual(chart_mod.MIN_POINTS, 2)
        chart = active_share_chart(FilingSource(), ["GRWX"], "2025-03-31", "2025-03-31")
        self.assertEqual(chart["series"], [])
        self.assertTrue(chart["notes"])

    def test_unknown_fund_and_empty_range_do_not_raise(self):
        chart = active_share_chart(FilingSource(), ["ZZZZ"], "2024-01-01", "2025-12-31")
        self.assertEqual(chart["series"], [])
        chart = active_share_chart(FilingSource(), ["GRWX"], "2025-12-31", "2024-01-01")
        self.assertEqual(chart["series"], [])

    def test_one_vendor_call_per_fund(self):
        src = FilingSource()
        active_share_chart(src, ["GRWX", "VALX", "NOFX"], "2024-01-01", "2025-12-31")
        self.assertEqual(src.calls, 3)


if __name__ == "__main__":
    unittest.main()
