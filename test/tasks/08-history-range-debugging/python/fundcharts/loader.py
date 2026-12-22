"""Turns vendor filings into holdings rows for a date range."""
from __future__ import annotations

from typing import Dict, List


def load_holdings(source, funds: List[str], start: str, end: str) -> List[Dict]:
    """Holdings rows {fund, period, ticker, weight} for each fund's reporting periods between start and end
    (ISO dates, inclusive)."""
    rows: List[Dict] = []
    for fund in funds:
        latest = None
        for f in source.filings(fund):
            # keep the most recent filing (amendments replace earlier ones)
            if latest is None or f["accepted"] > latest["accepted"]:
                latest = f
        if latest is None:
            continue
        for ticker, weight in latest["holdings"].items():
            rows.append({"fund": fund, "period": latest["period"], "ticker": ticker, "weight": weight})
    return rows
