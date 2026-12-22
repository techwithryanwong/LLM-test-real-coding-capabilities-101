"""Annual figures from quarterly statements, and rescaling window lengths when a chart changes frequency."""
from __future__ import annotations

from fractions import Fraction
from typing import Dict, List, Tuple

PER_YEAR = {"daily": 252, "weekly": 52, "monthly": 12, "quarterly": 4, "annual": 1}
QUARTERS = ("Q1", "Q2", "Q3", "Q4")


class NotWhole(ValueError):
    pass


def annual_from_quarters(rows: List[Dict], item: str, kind: str = "flow") -> List[Dict]:
    """One row per fiscal year: {fiscal_year, fiscal_period: "FY", date, value}.
    kind "flow" (revenue, cash flow): the year's four quarters added up.
    kind "balance" (cash, debt): the value at the end of the year (Q4)."""
    if kind not in ("flow", "balance"):
        raise ValueError(f"kind must be flow or balance, not {kind!r}")
    latest: Dict[Tuple[int, str], Dict] = {}
    for r in rows:
        if r.get("fiscal_period") not in QUARTERS:
            continue
        key = (int(r["fiscal_year"]), r["fiscal_period"])
        if key not in latest or r["filed"] > latest[key]["filed"]:
            latest[key] = r
    out = []
    for year in sorted({y for y, _ in latest}):
        qs = [latest.get((year, q)) for q in QUARTERS]
        if any(q is None or q.get(item) is None for q in qs):
            continue
        value = sum(q[item] for q in qs) if kind == "flow" else qs[3][item]
        out.append({"fiscal_year": year, "fiscal_period": "FY", "date": qs[3]["date"], "value": value})
    return out


def yoy_growth(annual: List[Dict]) -> List[Dict]:
    """Growth in % against the previous fiscal year: [{fiscal_year, growth_pct}] (2 decimals)."""
    by = {r["fiscal_year"]: r["value"] for r in annual}
    out = []
    for year in sorted(by):
        prev = by.get(year - 1)
        if prev:
            out.append({"fiscal_year": year, "growth_pct": round((by[year] / prev - 1) * 100, 2)})
    return out


def scale_count(n: int, old: str, new: str) -> int:
    """A window of n periods at the old frequency, in periods of the new frequency (same length of time),
    e.g. a 4-quarter lag is a 1-year lag. 1 stays 1 ("the previous period"). Raises NotWhole when the same
    length of time is not a whole number of new periods."""
    if n == 1:
        return 1
    x = Fraction(n) * PER_YEAR[new] / PER_YEAR[old]
    if x.denominator != 1 or x < 1:
        raise NotWhole(f"{n} {old} periods is {float(x):g} {new} periods")
    return int(x)
