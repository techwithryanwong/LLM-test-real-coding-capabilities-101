"""Fake market-data vendor: same endpoints, limits and quirks as the production vendor (see docs/vendor-api.md).

GET /v1/symbols?kind=&sector=&industry=   -> {"symbols": [{symbol, name, kind, sector, industry}]}
GET /v1/profile?symbol=X                  -> the profile (kind, sector, industry, listed, delisted, currencies …)
GET /v1/history?symbol=X&from=D&to=D      -> {"symbol", "rows": [{date, close, adjClose, volume, dividend, split}]}
                                             NEWEST FIRST, at most VENDOR_MAX_ROWS rows, no "truncated" flag
GET /v1/statements?symbol=X&page=N&limit=L -> {"symbol", "rows": [...], "page", "nextPage"}  newest period first;
                                             every filing, so a restated quarter appears once per revision
Header X-Api-Key required. Rate limit per key (token bucket): 429 + Retry-After when empty.
Symbols listed in VENDOR_DOWN answer 503 (an upstream feed outage).
GET /__stats, POST|GET /__reset            -> request counters (test harness only)

Env: VENDOR_DB, VENDOR_MAX_ROWS (5000), VENDOR_BUCKET (8), VENDOR_REFILL_PER_S (4), VENDOR_RETRY_AFTER (1), VENDOR_DOWN
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fakevendor import data

MAX_ROWS = int(os.environ.get("VENDOR_MAX_ROWS", "5000"))
BUCKET = float(os.environ.get("VENDOR_BUCKET", "8"))
REFILL = float(os.environ.get("VENDOR_REFILL_PER_S", "4"))
RETRY_AFTER = int(os.environ.get("VENDOR_RETRY_AFTER", "1"))
DOWN = {s.strip().upper() for s in os.environ.get("VENDOR_DOWN", "").split(",") if s.strip()}
KEYS = {"dev-key-123", "test-key-456"}
STATEMENT_PAGE_MAX = 40

_lock = threading.Lock()
_buckets = {}
_local = threading.local()
STATS = Counter()
PROFILES = {}


def _db():
    con = getattr(_local, "con", None)
    if con is None:
        path = os.environ.get("VENDOR_DB")
        con = _local.con = data.connect(Path(path) if path else None)
    return con


def _load_profiles():
    if not PROFILES:
        for r in _db().execute("SELECT symbol, json FROM profiles"):
            PROFILES[r["symbol"]] = json.loads(r["json"])
    return PROFILES


def _take(key: str) -> bool:
    now = time.monotonic()
    with _lock:
        tokens, last = _buckets.get(key, (BUCKET, now))
        tokens = min(BUCKET, tokens + (now - last) * REFILL)
        if tokens < 1:
            _buckets[key] = (tokens, now)
            return False
        _buckets[key] = (tokens - 1, now)
        return True


def _count(*names):
    with _lock:
        for n in names:
            STATS[n] += 1


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quiet
        pass

    def _send(self, code, body, headers=None):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        return self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/__stats":
            with _lock:
                return self._send(200, dict(STATS))
        if u.path == "/__reset":
            with _lock:
                STATS.clear()
                _buckets.clear()
            return self._send(200, {"ok": True})
        key = self.headers.get("X-Api-Key")
        if key not in KEYS:
            return self._send(401, {"error": "invalid api key"})
        if not _take(key):
            _count("429")
            return self._send(429, {"error": "rate limit exceeded"}, {"Retry-After": str(RETRY_AFTER)})
        profiles = _load_profiles()
        sym = (q.get("symbol") or "").upper()
        if u.path == "/v1/symbols":
            _count("symbols")
            out = [{k: p.get(k) for k in ("symbol", "name", "kind", "sector", "industry")} for p in profiles.values()
                   if all(not q.get(f) or (p.get(f) or "").lower() == q[f].lower() for f in ("kind", "sector", "industry"))]
            return self._send(200, {"symbols": sorted(out, key=lambda r: r["symbol"])})
        if u.path not in ("/v1/profile", "/v1/history", "/v1/statements"):
            return self._send(404, {"error": "not found"})
        endpoint = u.path.rsplit("/", 1)[1]
        _count(endpoint, f"{endpoint}:{sym}")
        if sym not in profiles:
            return self._send(404, {"error": f"unknown symbol {sym}"})
        if sym in DOWN and endpoint != "profile":
            return self._send(503, {"error": "upstream exchange feed unavailable"}, {"Retry-After": "1"})
        if endpoint == "profile":
            return self._send(200, profiles[sym])
        if endpoint == "history":
            a, b = q.get("from") or "1900-01-01", q.get("to") or "2100-01-01"
            cur = _db().execute(
                "SELECT date, close, adj_close, volume, dividend, split FROM prices WHERE symbol = ? AND date >= ? "
                "AND date <= ? ORDER BY date DESC LIMIT ?", (sym, a, b, MAX_ROWS))
            rows = [{"date": r[0], "close": r[1], "adjClose": r[2], "volume": r[3], "dividend": r[4], "split": r[5]}
                    for r in cur]
            return self._send(200, {"symbol": sym, "rows": rows})
        try:
            page = max(1, int(q.get("page") or 1))
            limit = min(STATEMENT_PAGE_MAX, max(1, int(q.get("limit") or 20)))
        except ValueError:
            return self._send(400, {"error": "page and limit must be integers"})
        cur = _db().execute(
            "SELECT period_end, fiscal_year, fiscal_quarter, revenue, net_income, eps, shares, currency, filed, revision "
            "FROM statements WHERE symbol = ? ORDER BY period_end DESC, revision DESC LIMIT ? OFFSET ?",
            (sym, limit + 1, (page - 1) * limit))
        rows = [{"periodEnd": r[0], "fiscalYear": r[1], "fiscalQuarter": r[2], "revenue": r[3], "netIncome": r[4],
                 "eps": r[5], "shares": r[6], "currency": r[7], "filed": r[8], "revision": r[9]} for r in cur]
        more = len(rows) > limit
        return self._send(200, {"symbol": sym, "rows": rows[:limit], "page": page, "nextPage": page + 1 if more else None})


def serve(port: int = 8801) -> ThreadingHTTPServer:
    data.ensure(Path(os.environ["VENDOR_DB"]) if os.environ.get("VENDOR_DB") else None)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    return srv


def main(argv=None):
    port = int((argv or sys.argv[1:] or ["8801"])[0])
    srv = serve(port)
    print(f"fakevendor listening on 127.0.0.1:{srv.server_address[1]} (max_rows={MAX_ROWS})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
