"""Full daily price history for charts."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List

WINDOW_YEARS = 15


def _plus_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year + years, day=28)


def load_history(api, symbol: str, start: str, end: str) -> Dict:
    """{"rows": [{date, close}] oldest first, "calls": vendor calls made, "capped": windows that came back full}."""
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    if a > b:
        raise ValueError(f"start {start} is after end {end}")
    calls_before = api.calls
    by_date: Dict[str, Dict] = {}
    capped: List[Dict] = []

    def fetch(lo: date, hi: date) -> None:
        rows = api.history(symbol, lo.isoformat(), hi.isoformat())
        if len(rows) >= api.max_rows:
            capped.append({"start": lo.isoformat(), "end": hi.isoformat()})
            if lo == hi:
                raise RuntimeError(f"{symbol}: one day returns {len(rows)} rows, more than the vendor limit")
            mid = lo + (hi - lo) // 2
            fetch(lo, mid)
            fetch(mid + timedelta(days=1), hi)
            return
        for r in rows:
            by_date[r["date"]] = r

    lo = a
    while lo <= b:
        hi = min(b, _plus_years(lo, WINDOW_YEARS) - timedelta(days=1))
        fetch(lo, hi)
        lo = hi + timedelta(days=1)
    return {"rows": [by_date[d] for d in sorted(by_date)], "calls": api.calls - calls_before, "capped": capped}
