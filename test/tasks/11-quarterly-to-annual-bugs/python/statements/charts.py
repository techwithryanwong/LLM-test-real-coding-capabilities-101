from __future__ import annotations

from typing import Dict

from .annual import annual_from_quarters, yoy_growth
from .source import quarterly


def revenue_growth_chart(symbol: str) -> Dict:
    annual = annual_from_quarters(quarterly(symbol), "revenue", "flow")
    return {"title": f"{symbol} revenue growth, fiscal years", "points": yoy_growth(annual)}
