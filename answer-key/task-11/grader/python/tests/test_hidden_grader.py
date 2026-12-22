import unittest

from statements.annual import NotWhole, annual_from_quarters, scale_count, yoy_growth
from statements.charts import revenue_growth_chart
from statements.source import quarterly


def vals(rows):
    return [(r["fiscal_year"], r["value"]) for r in rows]


class HiddenGrader(unittest.TestCase):
    def test_fiscal_year_not_calendar(self):
        got = annual_from_quarters(quarterly("ZETA"), "revenue", "flow")
        self.assertEqual(vals(got), [(2021, 820), (2023, 1055), (2024, 1180)])
        self.assertEqual(got[1]["date"], "2023-06-30")
        self.assertEqual({r["fiscal_period"] for r in got}, {"FY"})

    def test_growth_only_against_the_previous_year(self):
        self.assertEqual(revenue_growth_chart("ZETA")["points"], [{"fiscal_year": 2024, "growth_pct": 11.85}])

    def test_balance_takes_q4(self):
        self.assertEqual(vals(annual_from_quarters(quarterly("ZETA"), "cash", "balance")),
                         [(2021, 99), (2023, 115), (2024, 125)])

    def test_null_check_is_per_item(self):
        self.assertEqual(vals(annual_from_quarters(quarterly("ACME"), "cash", "balance")),
                         [(2020, 38), (2021, 50), (2022, 60), (2023, 66), (2024, 75)])
        self.assertEqual([y for y, _ in vals(annual_from_quarters(quarterly("ACME"), "revenue", "flow"))],
                         [2021, 2022, 2023, 2024])

    def test_restatement_wins(self):
        rows = quarterly("ZETA")
        fy23 = [r for r in annual_from_quarters(rows, "revenue", "flow") if r["fiscal_year"] == 2023][0]
        self.assertEqual(fy23["value"], 260 + 265 + 255 + 275)

    def test_input_order_does_not_matter(self):
        rows = quarterly("ZETA")
        self.assertEqual(annual_from_quarters(rows[::-1], "revenue", "flow"),
                         annual_from_quarters(rows, "revenue", "flow"))

    def test_yoy_skips_zero_and_gaps(self):
        annual = [{"fiscal_year": 2019, "value": 0}, {"fiscal_year": 2020, "value": 10},
                  {"fiscal_year": 2022, "value": 15}, {"fiscal_year": 2023, "value": 12}]
        self.assertEqual(yoy_growth(annual), [{"fiscal_year": 2023, "growth_pct": -20.0}])

    def test_scale_count(self):
        self.assertEqual(scale_count(1, "quarterly", "annual"), 1)
        self.assertEqual(scale_count(1, "daily", "annual"), 1)
        self.assertEqual(scale_count(4, "quarterly", "monthly"), 12)
        self.assertEqual(scale_count(36, "monthly", "quarterly"), 12)
        self.assertEqual(scale_count(252, "daily", "annual"), 1)
        self.assertEqual(scale_count(52, "weekly", "daily"), 252)
        for args in ((60, "daily", "weekly"), (2, "quarterly", "annual"), (3, "monthly", "annual")):
            with self.assertRaises(NotWhole, msg=str(args)):
                scale_count(*args)


if __name__ == "__main__":
    unittest.main()
