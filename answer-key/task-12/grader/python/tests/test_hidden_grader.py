import math
import unittest
from datetime import date

from prices.loader import load_history
from prices.vendor import PriceAPI


class Recording(PriceAPI):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.windows = []

    def history(self, symbol, start, end):
        self.windows.append((start, end))
        return super().history(symbol, start, end)


def years(a, b):
    a, b = date.fromisoformat(a), date.fromisoformat(b)
    return (b - a).days / 365.25


class HiddenGrader(unittest.TestCase):
    def test_default_limit_uses_three_windows(self):
        api = Recording()
        out = load_history(api, "OLDCO", "1990-01-01", "2025-12-31")
        self.assertEqual(out["calls"], 3)
        self.assertEqual(out["capped"], [])
        self.assertEqual(out["rows"], api._rows["OLDCO"])

    def test_windows_are_at_most_15_years_and_do_not_overlap(self):
        api = Recording()
        load_history(api, "OLDCO", "1990-01-01", "2025-12-31")
        ws = sorted(api.windows)
        for s, e in ws:
            self.assertLessEqual(years(s, e), 15.0)
        for (s1, e1), (s2, e2) in zip(ws, ws[1:]):
            self.assertLess(e1, s2)
        self.assertEqual(ws[0][0], "1990-01-01")
        self.assertEqual(ws[-1][1], "2025-12-31")

    def test_smaller_limit_is_detected_and_split(self):
        api = Recording(max_rows=300)
        out = load_history(api, "OLDCO", "1990-01-01", "2025-12-31")
        self.assertEqual(out["rows"], api._rows["OLDCO"])
        self.assertTrue(out["capped"])
        for w in out["capped"]:
            self.assertEqual(set(w), {"start", "end"})
        need = math.ceil(len(api._rows["OLDCO"]) / 300)
        self.assertLessEqual(out["calls"], 4 * need, "too many vendor calls")
        self.assertEqual(out["calls"], len(api.windows))

    def test_cap_exactly_at_limit_counts_as_cut_off(self):
        api = Recording(max_rows=5)
        rows = api._rows["MIDCO"]
        s, e = rows[100]["date"], rows[104]["date"]  # exactly 5 rows in range
        out = load_history(api, "MIDCO", s, e)
        self.assertEqual(out["rows"], rows[100:105])
        self.assertTrue(out["capped"])

    def test_partial_ranges_and_leap_day(self):
        api = Recording()
        out = load_history(api, "MIDCO", "2000-02-29", "2016-03-01")
        want = [r for r in api._rows["MIDCO"] if "2000-02-29" <= r["date"] <= "2016-03-01"]
        self.assertEqual(out["rows"], want)

    def test_before_listing_and_unknown(self):
        self.assertEqual(load_history(PriceAPI(), "NEWCO", "1990-01-01", "2004-12-31")["rows"], [])
        self.assertEqual(load_history(PriceAPI(), "NOPE", "1990-01-01", "2025-12-31")["rows"], [])

    def test_reversed_range(self):
        with self.assertRaises(ValueError):
            load_history(PriceAPI(), "OLDCO", "2020-01-01", "2019-01-01")

    def test_calls_counts_only_this_load(self):
        api = PriceAPI()
        load_history(api, "NEWCO", "2005-01-01", "2025-12-31")
        out = load_history(api, "NEWCO", "2005-01-01", "2025-12-31")
        self.assertEqual(out["calls"], 2)


if __name__ == "__main__":
    unittest.main()
