"""Fake market-data vendor. Behaves like the real one: at most MAX_ROWS rows per call, newest first, and
NO error or flag when a response was cut off."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List

MAX_ROWS = 5000
LISTED = {"OLDCO": date(1990, 1, 2), "NEWCO": date(2005, 6, 1), "MIDCO": date(1998, 3, 16)}
LAST = date(2025, 12, 31)


def _weekdays(a: date, b: date):
    d = a
    while d <= b:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


class PriceAPI:
    def __init__(self, max_rows: int = MAX_ROWS):
        self.max_rows = max_rows
        self.calls = 0
        self._rows: Dict[str, List[Dict]] = {}
        for sym, first in LISTED.items():
            rows = []
            for k, d in enumerate(_weekdays(first, LAST)):
                rows.append({"date": d.isoformat(), "close": round(10 + (k * 7919 % 1000) / 10, 2)})
            self._rows[sym] = rows

    def history(self, symbol: str, start: str, end: str) -> List[Dict]:
        """Daily closes with start <= date <= end (ISO dates), NEWEST FIRST, at most max_rows rows."""
        self.calls += 1
        rows = [dict(r) for r in self._rows.get(symbol, []) if start <= r["date"] <= end]
        return rows[::-1][: self.max_rows]
