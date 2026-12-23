"""Reproductions of the client ticket (docs/ticket.md). These fail today."""
import unittest

from chartlab import redraw
from tests import support


def names(spec):
    return [s["name"] for s in spec.get("series") or []]


class TicketTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = support.client()
        cls.lib = support.charts()

    def test_peer_chart_never_returns_a_chart_without_the_added_company(self):
        """c001 + NOVA: the chart came back "ok", the title names Novasoft, but there is no Novasoft line."""
        out = redraw.redraw(self.lib["c001"], {"symbols": ["HRBR", "SKYL", "PNTH", "WAVE", "NOVA"]}, self.client)
        if out["status"] == "ok":
            self.assertIn("Novasoft Inc", names(out["chart"]), "returned a chart without the company the user added")

    def test_added_company_is_drawn_on_the_software_chart(self):
        """c002 + CLDX: same symptom on a chart with no peer filter at all."""
        out = redraw.redraw(self.lib["c002"], {"symbols": ["NOVA", "CODX", "BYTE", "STAK", "CLDX"]}, self.client)
        self.assertEqual(out["status"], "ok", out.get("reason") or out.get("message"))
        self.assertIn("Cloudex Inc", names(out["chart"]))

    def test_since_2004_chart_starts_in_2004(self):
        spec = redraw.render(self.lib["c001"], self.client)
        first = min(s["data"][0][0] for s in spec["series"])
        self.assertLess(first, "2004-02-01", f"the chart says since 2004 but starts on {first}")


if __name__ == "__main__":
    unittest.main()
