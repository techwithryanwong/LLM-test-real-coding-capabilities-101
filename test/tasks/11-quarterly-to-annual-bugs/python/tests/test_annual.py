import unittest

from statements.annual import scale_count
from statements.charts import revenue_growth_chart


class Annual(unittest.TestCase):
    def test_acme_revenue_growth(self):
        pts = revenue_growth_chart("ACME")["points"]
        self.assertEqual(pts, [{"fiscal_year": 2022, "growth_pct": 13.04},
                               {"fiscal_year": 2023, "growth_pct": 7.69},
                               {"fiscal_year": 2024, "growth_pct": 14.29}])

    def test_four_quarter_lag_is_one_year(self):
        self.assertEqual(scale_count(4, "quarterly", "annual"), 1)
        self.assertEqual(scale_count(12, "monthly", "quarterly"), 4)


if __name__ == "__main__":
    unittest.main()
