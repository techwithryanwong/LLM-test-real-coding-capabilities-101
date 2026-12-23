import json
import threading
import unittest
import urllib.error
import urllib.request

from chartlab import api
from tests import support


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = api.App(charts=support.charts(), client=support.client())
        cls.srv = api.serve(0, app)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def call(self, path, body=None):
        req = urllib.request.Request(self.base + path, method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_list(self):
        code, body = self.call("/charts")
        self.assertEqual(code, 200)
        self.assertEqual(len(body["charts"]), 200)

    def test_controls(self):
        code, body = self.call("/charts/c014/controls")
        self.assertEqual(code, 200)
        self.assertEqual(body["chart"], "c014")

    def test_redraw_ok(self):
        code, body = self.call("/charts/c014/redraw", {"symbols": ["PRFZ", "GATE"]})
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok", body.get("reason"))

    def test_redraw_refused_is_422(self):
        code, body = self.call("/charts/c117/redraw", {"symbols": ["GARD", "FINF"]})
        self.assertEqual(code, 422)
        self.assertEqual(body["status"], "refused")

    def test_unknown_chart(self):
        self.assertEqual(self.call("/charts/nope/controls")[0], 404)


if __name__ == "__main__":
    unittest.main()
