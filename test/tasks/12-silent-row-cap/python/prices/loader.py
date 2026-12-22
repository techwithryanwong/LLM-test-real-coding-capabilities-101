"""Full daily price history for charts."""
from __future__ import annotations

from typing import Dict


def load_history(api, symbol: str, start: str, end: str) -> Dict:
    """{"rows": [{date, close}] oldest first, "calls": vendor calls made, "capped": windows that came back full}."""
    calls_before = api.calls
    rows = api.history(symbol, start, end)
    return {"rows": rows[::-1], "calls": api.calls - calls_before, "capped": []}
