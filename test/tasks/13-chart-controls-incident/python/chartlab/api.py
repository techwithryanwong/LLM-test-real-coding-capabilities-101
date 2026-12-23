"""HTTP API the web app calls.

    GET  /charts                      -> {"charts": [{id, title, description}]}
    GET  /charts/{id}                 -> the saved chart's spec with its defaults
    GET  /charts/{id}/controls        -> what the user may change (controls.controls_for)
    POST /charts/{id}/redraw          body {"symbols": [...], "start": "YYYY-MM-DD", "end": ..., "freq": ...}
                                      -> redraw.redraw(...) as JSON; 422 when refused, 200 otherwise

    python -m chartlab.api [port]     (VENDOR_URL / VENDOR_KEY say where the vendor is)
"""
from __future__ import annotations

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Optional

from chartlab import controls, library, redraw
from chartlab.client import Client, VendorError

_ROUTE = re.compile(r"^/charts/([A-Za-z0-9_-]+)(?:/(controls|redraw))?/?$")


class App:
    def __init__(self, charts: Optional[Dict] = None, client: Optional[Client] = None):
        self.charts = charts if charts is not None else library.load()
        self.client = client or Client()

    def handle(self, method: str, path: str, body: Optional[Dict]) -> tuple:
        if path.rstrip("/") == "/charts" and method == "GET":
            return 200, {"charts": [{"id": c.id, "title": c.title, "description": c.description}
                                    for c in self.charts.values()]}
        m = _ROUTE.match(path)
        if not m:
            return 404, {"error": "not found"}
        chart = self.charts.get(m.group(1))
        if chart is None:
            return 404, {"error": f"no chart {m.group(1)}"}
        action = m.group(2)
        if action is None and method == "GET":
            try:
                return 200, {"chart": redraw.render(chart, self.client), "defaults": chart.defaults}
            except VendorError as e:
                return 502, {"error": str(e)}
        if action == "controls" and method == "GET":
            return 200, controls.controls_for(chart)
        if action == "redraw" and method == "POST":
            if not isinstance(body, dict):
                return 400, {"error": "send a JSON object"}
            out = redraw.redraw(chart, body, self.client)
            return (422 if out["status"] == "refused" else 200), out
        return 405, {"error": "method not allowed"}


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            pass

        def _reply(self, code, body):
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self._reply(*app.handle("GET", self.path.split("?")[0], None))

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n).decode() or "null")
            except ValueError:
                return self._reply(400, {"error": "invalid JSON"})
            self._reply(*app.handle("POST", self.path.split("?")[0], body))

    return Handler


def serve(port: int = 8802, app: Optional[App] = None) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app or App()))
    srv.daemon_threads = True
    return srv


def main(argv=None):
    port = int((argv or sys.argv[1:] or ["8802"])[0])
    srv = serve(port)
    print(f"chartlab API on 127.0.0.1:{srv.server_address[1]}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
