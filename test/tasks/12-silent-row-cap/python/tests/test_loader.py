import unittest

from prices.loader import load_history
from prices.vendor import PriceAPI


class Loader(unittest.TestCase):
    def test_full_history_from_listing(self):
        api = PriceAPI()
        out = load_history(api, "OLDCO", "1990-01-01", "2025-12-31")
        self.assertEqual(out["rows"][0]["date"], "1990-01-02")
        self.assertEqual(out["rows"][-1]["date"], "2025-12-31")
        self.assertEqual(len(out["rows"]), len(api._rows["OLDCO"]))

    def test_oldest_first_and_unique(self):
        out = load_history(PriceAPI(), "OLDCO", "1990-01-01", "2025-12-31")
        dates = [r["date"] for r in out["rows"]]
        self.assertEqual(dates, sorted(set(dates)))


if __name__ == "__main__":
    unittest.main()
