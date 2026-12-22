import ast
import unittest

from redraw.patch import NotPatchable, patch
from tests import samples

PRICES = {t: [1.0, 2.0, float(i + 3)] for i, t in enumerate(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "SPX", "QQQ"])}


def run(code, *args):
    ns = {}
    exec(compile(code, "<chart>", "exec"), ns)
    return ns["build"](*(args or (PRICES,)))


def build(body):
    return "def build(prices):\n" + "\n".join("    " + l for l in body.strip().splitlines()) + "\n"


class HiddenGrader(unittest.TestCase):
    def test_tuple_and_set_and_order(self):
        code = build('a = ("AAA", "BBB")\nb = {"BBB", "AAA"}\nc = ["BBB", "AAA"]\nreturn a, sorted(b), c')
        a, b, c = run(patch(code, ["AAA", "BBB"], ["DDD", "EEE", "FFF"]))
        self.assertEqual((a, b, c), (("DDD", "EEE", "FFF"), ["DDD", "EEE", "FFF"], ["DDD", "EEE", "FFF"]))

    def test_dict_keys_renamed_values_kept(self):
        out = run(patch(samples.MOMENTUM, ["AAA", "BBB", "CCC"], ["DDD", "EEE", "FFF"]))
        self.assertEqual([r["color"] for r in out["rows"]], ["#1f77b4", "#ff7f0e", "#2ca02c"])

    def test_dict_cannot_change_size(self):
        with self.assertRaises(NotPatchable):
            patch(samples.MOMENTUM, ["AAA", "BBB", "CCC"], ["AAA", "BBB", "CCC", "DDD"])

    def test_lookup_by_ticker_is_logic(self):
        with self.assertRaises(NotPatchable) as cm:
            patch(build('t = ["AAA", "BBB"]\nreturn prices["AAA"]'), ["AAA", "BBB"], ["DDD", "EEE"])
        self.assertIn("AAA", str(cm.exception))

    def test_partial_list_is_logic(self):
        with self.assertRaises(NotPatchable):
            patch(build('t = ["AAA", "BBB"]\nhi = ["AAA"]\nreturn t, hi'), ["AAA", "BBB"], ["DDD", "EEE"])

    def test_fstring_run_with_new_count(self):
        code = build('n = 2\nreturn f"Top {n}: AAA, BBB"')
        self.assertEqual(run(patch(code, ["AAA", "BBB"], ["CCC", "DDD", "EEE"])), "Top 2: CCC, DDD, EEE")

    def test_fstring_literal_part_that_is_a_ticker(self):
        code = build('x = ["AAA"]\nreturn f"{len(x)}AAA"')
        self.assertEqual(run(patch(code, ["AAA"], ["DDD"])), "1DDD")

    def test_positional_text_same_count(self):
        code = build('t = ["AAA", "BBB"]\nreturn "AAA leads BBB"')
        self.assertEqual(run(patch(code, ["AAA", "BBB"], ["DDD", "EEE"])), "DDD leads EEE")

    def test_scattered_text_with_new_count_refused(self):
        with self.assertRaises(NotPatchable):
            patch(build('t = ["AAA", "BBB"]\nreturn "AAA leads BBB"'), ["AAA", "BBB"], ["AAA", "BBB", "CCC"])

    def test_swap_order_is_simultaneous(self):
        code = build('t = ["AAA", "BBB"]\nreturn t, "AAA vs BBB", "AAA leads"')
        self.assertEqual(run(patch(code, ["AAA", "BBB"], ["BBB", "AAA"])), (["BBB", "AAA"], "BBB vs AAA", "BBB leads"))

    def test_add_with_overlap_does_not_double_rewrite(self):
        out = run(patch(samples.LIST_ONLY, ["AAA", "BBB"], ["AAA", "BBB", "CCC"]))
        self.assertEqual(out["title"], "AAA vs BBB vs CCC")

    def test_other_separators(self):
        code = build('t = ("AAA", "BBB")\nreturn "AAA / BBB", "AAA and BBB"')
        self.assertEqual(run(patch(code, ["AAA", "BBB"], ["CCC", "DDD", "EEE"])),
                         ("CCC / DDD / EEE", "CCC and DDD and EEE"))

    def test_word_boundaries(self):
        code = build('t = ["AAA", "BBB"]\nreturn "AAA_close", "AAAX", "aaa", "XAAA", "AAA."')
        self.assertEqual(run(patch(code, ["AAA", "BBB"], ["DDD", "EEE"])), ("AAA_close", "AAAX", "aaa", "XAAA", "DDD."))

    def test_unchanged_request_returns_same_text(self):
        self.assertIs(patch(samples.BENCHMARK_LOGIC, ["AAA", "BBB", "SPX"], ["AAA", "BBB", "SPX"]),
                      samples.BENCHMARK_LOGIC)

    def test_output_is_valid_python_and_nothing_else_changes(self):
        out = patch(samples.MOMENTUM, ["AAA", "BBB", "CCC"], ["DDD", "EEE", "FFF"])
        ast.parse(out)
        self.assertNotIn("AAA", out.replace("AAAX", ""))
        self.assertIn("#1f77b4", out)


if __name__ == "__main__":
    unittest.main()
