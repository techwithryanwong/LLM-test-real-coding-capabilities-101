"""Turns vendor filings into holdings rows for a date range."""
from __future__ import annotations

from typing import Dict, List


def load_holdings(source, funds: List[str], start: str, end: str) -> List[Dict]:
    """Holdings rows {fund, period, ticker, weight} for each fund's reporting periods between start and end
    (ISO dates, inclusive). One filing per period: the latest accepted one (amendments replace earlier filings)."""
    rows: List[Dict] = []
    for fund in dict.fromkeys(funds):
        by_period: Dict[str, dict] = {}
        for f in source.filings(fund):
            if not (start <= f["period"] <= end):
                continue
            cur = by_period.get(f["period"])
            if cur is None or f["accepted"] > cur["accepted"]:
                by_period[f["period"]] = f
        for period in sorted(by_period):
            for ticker, weight in by_period[period]["holdings"].items():
                rows.append({"fund": fund, "period": period, "ticker": ticker, "weight": weight})
    return rows
