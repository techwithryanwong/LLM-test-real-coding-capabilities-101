import unittest

from redraw.patch import NotPatchable, patch
from tests import samples

PRICES = {t: [1.0, 2.0, float(i + 3)] for i, t in enumerate(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "SPX", "QQQ"])}


def run(code):
    ns = {}
    exec(compile(code, "<chart>", "exec"), ns)
    return ns["build"](PRICES)


class Patch(unittest.TestCase):
    def test_swap_same_count(self):
        out = run(patch(samples.MOMENTUM, ["AAA", "BBB", "CCC"], ["DDD", "EEE", "FFF"]))
        self.assertEqual([r["name"] for r in out["rows"]], ["DDD", "EEE", "FFF"])
        self.assertEqual(out["title"], "Price momentum: DDD, EEE, FFF")

    def test_other_text_is_left_alone(self):
        out = run(patch(samples.MOMENTUM, ["AAA", "BBB", "CCC"], ["DDD", "EEE", "FFF"]))
        self.assertEqual(out["note"], "3 companies; AAAX and the aaa fund are excluded")

    def test_ticker_in_logic_is_refused(self):
        with self.assertRaises(NotPatchable):
            patch(samples.BENCHMARK_LOGIC, ["AAA", "BBB", "SPX"], ["DDD", "EEE", "QQQ"])

    def test_add_a_ticker(self):
        out = run(patch(samples.LIST_ONLY, ["AAA", "BBB"], ["AAA", "BBB", "CCC"]))
        self.assertEqual([r["name"] for r in out["rows"]], ["AAA", "BBB", "CCC"])
        self.assertEqual(out["title"], "AAA vs BBB vs CCC")


if __name__ == "__main__":
    unittest.main()
