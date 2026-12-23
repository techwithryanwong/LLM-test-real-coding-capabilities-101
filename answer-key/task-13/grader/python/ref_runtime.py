"""Helpers the saved chart code may call, and the sandbox that runs that code.

Saved code is plain Python written by the chart builder. It runs with a small set of builtins plus the helpers
below. Series are lists of (date, value) pairs, oldest first, dates as ISO strings.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

Point = Tuple[str, float]

PERIODS_PER_YEAR = {"daily": 252, "weekly": 52, "monthly": 12}


def periods_per_year(freq: str) -> int:
    return PERIODS_PER_YEAR.get(freq, 252)


def rebase(points: Sequence[Point], base: float = 100.0) -> List[Point]:
    """Rebase a series so its first value is `base`."""
    if not points or not points[0][1]:
        return []
    first = points[0][1]
    return [(d, round(base * v / first, 4)) for d, v in points]


def drawdown(points: Sequence[Point]) -> List[Point]:
    """Percent below the running peak (0 at a new high, negative otherwise)."""
    out, peak = [], None
    for d, v in points:
        peak = v if peak is None else max(peak, v)
        out.append((d, round(100.0 * (v / peak - 1.0), 4) if peak else 0.0))
    return out


def returns(points: Sequence[Point]) -> List[Point]:
    return [(points[i][0], points[i][1] / points[i - 1][1] - 1.0) for i in range(1, len(points)) if points[i - 1][1]]


def rolling_vol(points: Sequence[Point], window: int) -> List[Point]:
    """Annualised volatility (percent) of period returns over a trailing window of `window` periods."""
    r = returns(points)
    out = []
    for i in range(window - 1, len(r)):
        chunk = [x for _, x in r[i - window + 1:i + 1]]
        mean = sum(chunk) / len(chunk)
        var = sum((x - mean) ** 2 for x in chunk) / max(1, len(chunk) - 1)
        out.append((r[i][0], round(100.0 * math.sqrt(var * window), 4)))
    return out


def moving_average(points: Sequence[Point], window: int) -> List[Point]:
    out, total = [], 0.0
    for i, (d, v) in enumerate(points):
        total += v
        if i >= window:
            total -= points[i - window][1]
        if i >= window - 1:
            out.append((d, round(total / window, 4)))
    return out


def _value_on_or_before(points: Sequence[Point], day: str) -> Optional[float]:
    best = None
    for d, v in points:
        if d <= day:
            best = v
        else:
            break
    return best


def trailing_return(points: Sequence[Point], years: int) -> Optional[float]:
    """Total return (percent) over the trailing `years`, or None when the series is shorter than that."""
    if not points:
        return None
    end_d, end_v = points[-1]
    e = date.fromisoformat(end_d)
    try:
        start = e.replace(year=e.year - years)
    except ValueError:  # 29 Feb
        start = e.replace(year=e.year - years, day=28)
    if points[0][0] > start.isoformat():
        return None
    v0 = _value_on_or_before(points, start.isoformat())
    return round(100.0 * (end_v / v0 - 1.0), 2) if v0 else None


def trailing_set(points: Sequence[Point]) -> List[Optional[float]]:
    return [trailing_return(points, y) for y in (1, 3, 5)]


def yoy(rows: Sequence[Dict], field: str = "revenue") -> Optional[float]:
    """Growth (percent) of the latest quarter's `field` over the same quarter a year earlier."""
    if len(rows) < 5:
        return None
    last, year_ago = rows[-1][field], rows[-5][field]
    return round(100.0 * (last / year_ago - 1.0), 2) if year_ago else None


def margin_series(rows: Sequence[Dict]) -> List[Point]:
    """Net margin (percent) per quarter."""
    return [(r["periodEnd"], round(100.0 * r["netIncome"] / r["revenue"], 3)) for r in rows if r["revenue"]]


def basket(series: Iterable[Sequence[Point]]) -> List[Point]:
    """Equal-weight basket of rebased series, on the dates every member has."""
    rebased = [dict(rebase(s)) for s in series if s]
    if not rebased:
        return []
    common = sorted(set.intersection(*(set(r) for r in rebased)))
    return [(d, round(sum(r[d] for r in rebased) / len(rebased), 4)) for d in common]


def join_names(names: Sequence[str]) -> str:
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


HELPERS = {f.__name__: f for f in (periods_per_year, rebase, drawdown, returns, rolling_vol, moving_average,
                                    trailing_return, trailing_set, yoy, margin_series, basket, join_names)}
SAFE_BUILTINS = {n: __builtins__[n] if isinstance(__builtins__, dict) else getattr(__builtins__, n) for n in (
    "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "int", "isinstance", "len", "list", "map",
    "max", "min", "range", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip", "KeyError",
    "ValueError", "Exception")}


class StepFailed(Exception):
    """Saved code raised while running."""


def run(code: str, env: Dict, out: str) -> object:
    """Run saved code with `env` plus the helpers; return the variable `out` it must set."""
    g = {"__builtins__": SAFE_BUILTINS, **HELPERS, **env}
    try:
        exec(compile(code, "<chart code>", "exec"), g)
    except Exception as e:  # saved code is data: any error is a failed step
        raise StepFailed(f"{type(e).__name__}: {e}") from e
    if out not in g:
        raise StepFailed(f"the code did not set {out}")
    return g[out]
