"""Client for the market-data vendor (docs/vendor-api.md).

    c = Client()                       # VENDOR_URL / VENDOR_KEY from the environment
    c.history("HRBR", "2004-01-01", "2025-12-31")   # daily rows, oldest first
    c.statements("HRBR")                            # quarterly rows, oldest first, latest revision of each quarter

Retries 429 (waits Retry-After) and 503 (a few times, then VendorError). Responses are cached in memory.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

DEFAULT_URL = "http://127.0.0.1:8801"
DEFAULT_KEY = "dev-key-123"


class VendorError(Exception):
    """The vendor failed or refused the request."""


class UnknownSymbol(VendorError):
    pass


class Cache:
    """Small thread-safe TTL cache."""

    def __init__(self, ttl: float = 600.0, clock: Callable[[], float] = time.time):
        self.ttl = ttl
        self.clock = clock
        self._data: Dict[Tuple, Tuple[object, float]] = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            hit = self._data.get(key)
        if hit is None:
            return None
        value, stored = hit
        if self.clock() - stored >= self.ttl:
            return None
        return value

    def put(self, key, value) -> None:
        with self._lock:
            self._data[key] = (value, self.clock())  # not int(): rounding down made fresh entries look older

    def fresh(self, key) -> bool:
        return self.get(key) is not None

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


class Client:
    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None, timeout: float = 20.0,
                 max_retries: int = 8, cache_ttl: float = 600.0, sleep: Callable[[float], None] = time.sleep):
        self.base_url = (base_url or os.environ.get("VENDOR_URL") or DEFAULT_URL).rstrip("/")
        self.api_key = api_key or os.environ.get("VENDOR_KEY") or DEFAULT_KEY
        self.timeout = timeout
        self.max_retries = max_retries
        self.sleep = sleep
        self.cache = Cache(cache_ttl)
        self.calls = 0  # requests actually sent (cache misses, retries included)

    # -- transport ---------------------------------------------------------------------------------------------

    def _get(self, path: str, **params) -> Dict:
        key = (path, tuple(sorted((k, str(v)) for k, v in params.items() if v is not None)))
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        url = f"{self.base_url}{path}?{urllib.parse.urlencode(dict(key[1]))}"
        unavailable = 0
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(url, headers={"X-Api-Key": self.api_key})
            self.calls += 1
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = json.loads(resp.read().decode())
                self.cache.put(key, body)
                return body
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    self.sleep(float(e.headers.get("Retry-After") or 1))
                    continue
                if e.code == 503 and unavailable < 2:
                    unavailable += 1
                    self.sleep(float(e.headers.get("Retry-After") or 1))
                    continue
                detail = _error_text(e)
                if e.code == 404 and "unknown symbol" in detail:
                    raise UnknownSymbol(detail) from None
                raise VendorError(f"{path} {e.code}: {detail}") from None
            except urllib.error.URLError as e:
                raise VendorError(f"vendor unreachable at {self.base_url}: {e.reason}") from None
        raise VendorError(f"{path}: still rate limited after {self.max_retries} retries")

    # -- endpoints ---------------------------------------------------------------------------------------------

    def profile(self, symbol: str) -> Dict:
        return self._get("/v1/profile", symbol=symbol.upper())

    def symbols(self, kind: Optional[str] = None, sector: Optional[str] = None,
                industry: Optional[str] = None) -> List[Dict]:
        return self._get("/v1/symbols", kind=kind, sector=sector, industry=industry)["symbols"]

    def history(self, symbol: str, start: str, end: str) -> List[Dict]:
        """Daily rows from `start` to `end` (ISO dates, inclusive), oldest first.

        The vendor returns at most a fixed number of rows per call, newest first, and does not say when it cut
        a response short. So we page backwards: ask again up to the day before the oldest row we got, until a
        call comes back empty or reaches `start`. This works whatever the cap is; we never assume 5,000."""
        sym = symbol.upper()
        by_date: Dict[str, Dict] = {}
        to = end
        first_len = None
        while True:
            rows = self._get("/v1/history", symbol=sym, **{"from": start, "to": to})["rows"]
            if not rows:
                break
            for r in rows:
                by_date.setdefault(r["date"], r)
            oldest = min(r["date"] for r in rows)
            if first_len is None:
                first_len = len(rows)
            if oldest <= start or len(rows) < first_len:
                break  # reached the start, or a short page: nothing older left
            to = (date.fromisoformat(oldest) - timedelta(days=1)).isoformat()
            if to < start:
                break
        return [by_date[d] for d in sorted(by_date)]

    def statements(self, symbol: str) -> List[Dict]:
        """Quarterly statement rows, oldest first; a restated quarter keeps only its latest revision."""
        rows, page = [], 1
        while page:
            body = self._get("/v1/statements", symbol=symbol.upper(), page=page, limit=40)
            rows.extend(body["rows"])
            page = body.get("nextPage")
        latest: Dict[str, Dict] = {}
        for r in rows:
            if r["periodEnd"] not in latest or r["revision"] > latest[r["periodEnd"]]["revision"]:
                latest[r["periodEnd"]] = r
        return [latest[k] for k in sorted(latest)]


def _error_text(e: urllib.error.HTTPError) -> str:
    try:
        return json.loads(e.read().decode()).get("error", "")
    except Exception:
        return e.reason or ""
