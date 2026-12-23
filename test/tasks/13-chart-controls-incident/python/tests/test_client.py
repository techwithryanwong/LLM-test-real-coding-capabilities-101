import time
import unittest

from chartlab.client import Cache, UnknownSymbol, VendorError
from fakevendor import server
from tests import support


class ClientTest(unittest.TestCase):
    def test_profile(self):
        p = support.client().profile("hrbr")
        self.assertEqual(p["symbol"], "HRBR")
        self.assertEqual(p["industry"], "Lodging")
        self.assertEqual(p["kind"], "stock")

    def test_unknown_symbol(self):
        with self.assertRaises(UnknownSymbol):
            support.client().profile("ZZZZ")

    def test_symbols_filter(self):
        rows = support.client().symbols(kind="etf")
        self.assertGreaterEqual(len(rows), 15)
        self.assertTrue(all(r["kind"] == "etf" for r in rows))

    def test_history_is_oldest_first_and_in_range(self):
        rows = support.client().history("SKYL", "2021-01-01", "2021-12-31")
        dates = [r["date"] for r in rows]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(dates[0], "2021-01-01")
        self.assertEqual(dates[-1], "2021-12-31")
        self.assertEqual(len(dates), len(set(dates)))

    def test_delisted_history_stops(self):
        rows = support.client().history("DIME", "2018-01-01", "2025-12-31")
        self.assertEqual(rows[-1]["date"], "2019-06-28")

    def test_statements_keep_latest_revision(self):
        rows = support.client().statements("ALOY")
        periods = [r["periodEnd"] for r in rows]
        self.assertEqual(periods, sorted(set(periods)))
        restated = [r for r in rows if r["periodEnd"] == "2015-09-30"]
        self.assertEqual([r["revision"] for r in restated], [1])

    def test_rate_limit_is_retried(self):
        old = server.BUCKET, server.REFILL
        server.BUCKET, server.REFILL = 2, 10
        try:
            c = support.client(sleep=lambda s: time.sleep(0.1))
            before = server.STATS["429"]
            for s in ("HRBR", "SKYL", "PNTH", "WAVE", "ELMS", "CRST"):
                self.assertEqual(c.profile(s)["symbol"], s)
            self.assertGreater(server.STATS["429"], before)
        finally:
            server.BUCKET, server.REFILL = old

    def test_outage_is_reported(self):
        server.DOWN.add("BAYH")
        try:
            with self.assertRaises(VendorError):
                support.client(sleep=lambda s: None).history("BAYH", "2024-01-01", "2024-02-01")
        finally:
            server.DOWN.discard("BAYH")

    def test_responses_are_cached(self):
        c = support.client()
        c.history("ORCH", "2020-01-01", "2020-03-31")
        n = c.calls
        c.history("ORCH", "2020-01-01", "2020-03-31")
        self.assertEqual(c.calls, n)


class CacheTest(unittest.TestCase):
    def test_cache_expires(self):
        now = [1000.0]
        c = Cache(ttl=10, clock=lambda: now[0])
        c.put("k", 1)
        now[0] += 9
        self.assertEqual(c.get("k"), 1)
        now[0] += 2
        self.assertIsNone(c.get("k"))

    def test_cache_freshness(self):
        c = Cache(ttl=1.0)
        c.put("k", "v")
        time.sleep(0.3)
        self.assertTrue(c.fresh("k"), "an entry 0.3 s old should still be fresh with a 1 s TTL")


if __name__ == "__main__":
    unittest.main()
