import ast
import unittest

from chartlab.patch import Change, NotPatchable, patch_code, patch_plan, rewrite_text

NAMES = {"HRBR": "Harbor Lodging Inc", "SKYL": "Skyline Hotels Inc", "PNTH": "Pinnacle Hospitality Inc",
         "NOVA": "Novasoft Inc", "ELMS": "Elm Street Inns Inc"}


def change(new, old=("HRBR", "SKYL", "PNTH"), **kw):
    return Change(old_symbols=list(old), new_symbols=list(new), names=NAMES, **kw)


def run(code):
    g = {}
    exec(code, g)
    return g


class PatchTest(unittest.TestCase):
    def test_swap_in_a_list(self):
        code, _ = patch_code('SYMBOLS = ["HRBR", "SKYL", "PNTH"]\n', change(["HRBR", "SKYL", "ELMS"]))
        self.assertEqual(run(code)["SYMBOLS"], ["HRBR", "SKYL", "ELMS"])

    def test_add_and_drop_in_a_list(self):
        code, _ = patch_code('SYMBOLS = ["HRBR", "SKYL", "PNTH"]\n', change(["SKYL", "PNTH", "NOVA", "ELMS"]))
        self.assertEqual(run(code)["SYMBOLS"], ["SKYL", "PNTH", "NOVA", "ELMS"])

    def test_dict_of_colors_gets_one_entry_per_company(self):
        src = 'COLORS = {"HRBR": "#111", "SKYL": "#222", "PNTH": "#333"}\n'
        code, _ = patch_code(src, change(["HRBR", "PNTH", "NOVA"]))
        self.assertEqual(list(run(code)["COLORS"]), ["HRBR", "PNTH", "NOVA"])

    def test_dict_of_names_uses_the_new_names(self):
        src = 'LABELS = {"HRBR": "Harbor Lodging Inc", "SKYL": "Skyline Hotels Inc", "PNTH": "Pinnacle Hospitality Inc"}\n'
        code, _ = patch_code(src, change(["HRBR", "SKYL", "PNTH", "NOVA"]))
        self.assertEqual(run(code)["LABELS"]["NOVA"], "Novasoft Inc")

    def test_title_lists_the_new_names(self):
        t = rewrite_text("Harbor Lodging Inc, Skyline Hotels Inc and Pinnacle Hospitality Inc: price performance",
                         change(["HRBR", "NOVA"]))
        self.assertEqual(t, "Harbor Lodging Inc and Novasoft Inc: price performance")

    def test_title_swaps_one_ticker(self):
        self.assertEqual(rewrite_text("HRBR vs SKYL", change(["HRBR", "ELMS", "PNTH"])), "HRBR vs ELMS")

    def test_period_in_text(self):
        ch = change(["HRBR", "SKYL", "PNTH"], old_start="2004-01-02", new_start="2015-01-02")
        self.assertEqual(rewrite_text("Peers since 2004", ch), "Peers since 2015")

    def test_frequency_in_text(self):
        ch = change(["HRBR", "SKYL", "PNTH"], old_freq="weekly", new_freq="monthly")
        self.assertEqual(rewrite_text("Weekly, rebased", ch), "Monthly, rebased")

    def test_plan_steps_follow_the_picks(self):
        plan = [{"op": "prices", "symbols": ["HRBR", "SKYL", "PNTH"], "start": "2004-01-02", "end": "2025-12-31",
                 "freq": "weekly", "as": "prices"},
                {"op": "prices", "symbols": ["BRDM"], "start": "2004-01-02", "end": "2025-12-31", "freq": "weekly",
                 "as": "bench"}]
        out = patch_plan(plan, change(["HRBR", "NOVA"], old_start="2004-01-02", new_start="2020-01-02",
                                      old_freq="weekly", new_freq="daily"))
        self.assertEqual(out[0]["symbols"], ["HRBR", "NOVA"])
        self.assertEqual(out[1]["symbols"], ["BRDM"])
        self.assertEqual({s["start"] for s in out}, {"2020-01-02"})
        self.assertEqual({s["freq"] for s in out}, {"daily"})
        self.assertEqual(plan[0]["symbols"], ["HRBR", "SKYL", "PNTH"], "the saved plan must not change")

    def test_swap_in_per_company_code(self):
        src = ('first = data["prices"]["HRBR"]\nsecond = data["prices"]["SKYL"]\nthird = data["prices"]["PNTH"]\n'
               'result = [("HRBR", first), ("SKYL", second), ("PNTH", third)]\n')
        code, _ = patch_code(src, change(["HRBR", "ELMS", "PNTH"]))
        g = {"data": {"prices": {"HRBR": 1, "ELMS": 2, "PNTH": 3}}}
        exec(code, g)
        self.assertEqual(g["result"], [("HRBR", 1), ("ELMS", 2), ("PNTH", 3)])

    def test_dropping_a_company_read_outside_a_list_is_not_patchable(self):
        src = ('first = data["prices"]["HRBR"]\nsecond = data["prices"]["SKYL"]\nthird = data["prices"]["PNTH"]\n'
               'result = [("HRBR", first), ("SKYL", second), ("PNTH", third)]\n')
        with self.assertRaises(NotPatchable):
            patch_code(src, change(["HRBR", "SKYL"]))

    def test_output_is_valid_python(self):
        src = 'SYMBOLS = ["HRBR", "SKYL", "PNTH"]\nTITLE = f"{len(SYMBOLS)} lodging names since 2004"\n'
        code, _ = patch_code(src, change(["NOVA"], old_start="2004-01-02", new_start="2010-01-04"))
        ast.parse(code)
        self.assertIn("since 2010", code)


if __name__ == "__main__":
    unittest.main()
