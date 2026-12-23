import unittest

from chartlab import controls
from tests import support


class ControlsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = support.client()
        cls.lib = support.charts()

    def test_controls_shape(self):
        c = controls.controls_for(self.lib["c014"])
        self.assertEqual(c["companies"]["default"], ["PRFZ", "QUJH", "SILC", "WAFR", "TECF"])
        self.assertEqual(c["companies"]["max"], controls.MAX_COMPANIES)
        self.assertIn("monthly", c["frequency"]["choices"])

    def test_statement_charts_take_companies_only(self):
        self.assertEqual(controls.controls_for(self.lib["c117"])["companies"]["kinds"], ["stock"])

    def test_one_company_chart(self):
        self.assertEqual(controls.controls_for(self.lib["c181"])["companies"]["max"], 1)

    def test_defaults_are_valid(self):
        for chart in list(self.lib.values())[:40]:
            p = controls.validate(chart, {}, self.client)
            self.assertEqual(p["symbols"], chart.symbols)

    def test_tickers_are_cleaned(self):
        p = controls.validate(self.lib["c014"], {"symbols": " prfz, gate  GATE"}, self.client)
        self.assertEqual(p["symbols"], ["PRFZ", "GATE"])

    def test_unknown_ticker_is_refused(self):
        with self.assertRaises(controls.Refused) as e:
            controls.validate(self.lib["c014"], {"symbols": ["PRFZ", "ZZZZ"]}, self.client)
        self.assertIn("ZZZZ", str(e.exception))

    def test_bad_period_is_refused(self):
        for picks in ({"start": "2020-13-01"}, {"start": "2024-01-02", "end": "2023-01-02"}, {"start": "1999-01-04"}):
            with self.assertRaises(controls.Refused):
                controls.validate(self.lib["c014"], picks, self.client)

    def test_too_many_companies(self):
        syms = [p["symbol"] for p in self.client.symbols(industry="Software")][:13]
        with self.assertRaises(controls.Refused):
            controls.validate(self.lib["c014"], {"symbols": syms}, self.client)


if __name__ == "__main__":
    unittest.main()
