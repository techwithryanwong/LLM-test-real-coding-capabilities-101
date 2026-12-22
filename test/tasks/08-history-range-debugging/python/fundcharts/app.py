"""The 'active share over time' chart endpoint."""
from __future__ import annotations

from typing import Dict, List

from .chart import build_series
from .loader import load_holdings
from .metrics import active_share


def active_share_chart(source, funds: List[str], start: str, end: str) -> Dict:
    rows = load_holdings(source, funds, start, end)
    return build_series(active_share(rows, source.index_weights), funds)
