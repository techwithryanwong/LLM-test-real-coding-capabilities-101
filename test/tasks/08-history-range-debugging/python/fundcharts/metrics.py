"""Active share: how different a fund's holdings are from the index (0 = same as the index, 1 = no overlap)."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Tuple


def active_share(rows: List[Dict], index_weights: Dict[str, float]) -> Dict[str, List[Tuple[str, float]]]:
    by: Dict[Tuple[str, str], Dict[str, float]] = defaultdict(dict)
    for r in rows:
        by[(r["fund"], r["period"])][r["ticker"]] = float(r["weight"])
    out: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
    for (fund, period), w in sorted(by.items()):
        tickers = set(w) | set(index_weights)
        value = 0.5 * sum(abs(w.get(t, 0.0) - index_weights.get(t, 0.0)) for t in tickers)
        out[fund].append((period, round(value, 6)))
    return dict(out)
