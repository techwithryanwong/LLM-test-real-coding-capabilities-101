import unittest

from fundcharts.app import active_share_chart
from fundcharts.source import FilingSource


def points(chart, fund):
    for s in chart["series"]:
        if s["name"] == fund:
            return [(p["date"], p["value"]) for p in s["points"]]
    return None


class ActiveShareChart(unittest.TestCase):
    def test_growth_fund_has_a_line_for_the_year(self):
        chart = active_share_chart(FilingSource(), ["GRWX"], "2024-03-31", "2025-03-31")
        got = points(chart, "GRWX")
        self.assertIsNotNone(got, f"no GRWX line; notes: {chart['notes']}")
        self.assertEqual([d for d, _ in got], ["2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31", "2025-03-31"])

    def test_two_funds_side_by_side(self):
        chart = active_share_chart(FilingSource(), ["GRWX", "VALX"], "2024-01-01", "2025-12-31")
        self.assertEqual(len(points(chart, "VALX") or []), 3, chart["notes"])
        self.assertEqual(len(points(chart, "GRWX") or []), 5, chart["notes"])

    def test_known_value(self):
        chart = active_share_chart(FilingSource(), ["GRWX"], "2024-03-31", "2025-03-31")
        self.assertAlmostEqual(dict(points(chart, "GRWX") or [])["2024-09-30"], 0.7, places=6)


if __name__ == "__main__":
    unittest.main()
