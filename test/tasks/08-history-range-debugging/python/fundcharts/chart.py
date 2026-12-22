"""Chart series. A line needs at least two points; funds with less history get a note instead of a line."""
from __future__ import annotations

from typing import Dict, List, Tuple

MIN_POINTS = 2


def build_series(metrics: Dict[str, List[Tuple[str, float]]], funds: List[str]) -> Dict:
    series, notes = [], []
    for fund in funds:
        points = metrics.get(fund, [])
        if len(points) < MIN_POINTS:
            notes.append(f"{fund}: not enough history in the selected period")
            continue
        series.append({"name": fund, "points": [{"date": d, "value": v} for d, v in points]})
    return {"series": series, "notes": notes}
