"""Annual figures from quarterly statements, and rescaling window lengths when a chart changes frequency."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List

PER_YEAR = {"daily": 252, "weekly": 52, "monthly": 12, "quarterly": 4, "annual": 1}


class NotWhole(ValueError):
    pass


def annual_from_quarters(rows: List[Dict], item: str, kind: str = "flow") -> List[Dict]:
    """One row per fiscal year: {fiscal_year, fiscal_period: "FY", date, value}.
    kind "flow" (revenue, cash flow): the year's four quarters added up.
    kind "balance" (cash, debt): the value at the end of the year (Q4)."""
    by = defaultdict(list)
    for r in rows:
        by[int(r["date"][:4])].append(r)
    out = []
    for year, rs in sorted(by.items()):
        out.append({"fiscal_year": year, "fiscal_period": "FY", "date": max(r["date"] for r in rs),
                    "value": sum(r[item] for r in rs if r[item] is not None)})
    return out


def yoy_growth(annual: List[Dict]) -> List[Dict]:
    """Growth in % against the previous fiscal year: [{fiscal_year, growth_pct}] (2 decimals)."""
    out = []
    for prev, cur in zip(annual, annual[1:]):
        if prev["value"]:
            out.append({"fiscal_year": cur["fiscal_year"],
                        "growth_pct": round((cur["value"] / prev["value"] - 1) * 100, 2)})
    return out


def scale_count(n: int, old: str, new: str) -> int:
    """A window of n periods at the old frequency, in periods of the new frequency (same length of time),
    e.g. a 4-quarter lag is a 1-year lag. 1 stays 1 ("the previous period"). Raises NotWhole when the same
    length of time is not a whole number of new periods."""
    return round(n * PER_YEAR[old] / PER_YEAR[new])
