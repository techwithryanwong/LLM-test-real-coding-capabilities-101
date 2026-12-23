"""What a user may change on each library chart, and validation of their picks.

    controls_for(chart)                 -> the controls the web app shows (companies, period, frequency)
    validate(chart, picks, client)      -> the picks, cleaned; raises Refused with a message the user sees

Product rule (docs/architecture.md): the controls must not accept a pick the chart cannot draw. If a chart can't
show something, say so up front instead of returning a chart without it.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Dict, List, Optional

from chartlab.client import Client, UnknownSymbol

MAX_COMPANIES = 12
FIRST_DAY = "2004-01-01"
LAST_DAY = "2025-12-31"
FREQS = ("daily", "weekly", "monthly")
_TICKER = re.compile(r"^[A-Z]{1,6}$")


class Refused(Exception):
    """The picks can't be drawn on this chart; the message is shown to the user."""


def _kinds(chart) -> List[str]:
    """Which kinds of symbol the chart can draw. Statement data exists only for companies."""
    if any(step["op"] == "statements" for step in chart.plan):
        return ["stock"]
    return ["stock", "etf"]


def controls_for(chart) -> Dict:
    n = len(chart.symbols)
    freq_steps = [s for s in chart.plan if "freq" in s]
    return {
        "chart": chart.id,
        "companies": {"default": chart.symbols, "min": 1, "max": 1 if n == 1 else MAX_COMPANIES,
                      "kinds": _kinds(chart)},
        "period": {"default": {"start": chart.defaults.get("start"), "end": chart.defaults.get("end")},
                   "earliest": FIRST_DAY, "latest": LAST_DAY},
        "frequency": {"default": chart.defaults.get("freq"), "choices": list(FREQS) if freq_steps else []},
    }


def _day(v: Optional[str], what: str) -> Optional[str]:
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(v).isoformat()
    except (TypeError, ValueError):
        raise Refused(f"{what} must be a date like 2015-06-30") from None


def validate(chart, picks: Dict, client: Client) -> Dict:
    """Clean and check the user's picks. Missing picks mean the chart's defaults."""
    c = controls_for(chart)
    syms = picks.get("symbols") or chart.symbols
    if isinstance(syms, str):
        syms = [s for s in re.split(r"[\s,]+", syms) if s]
    syms = list(dict.fromkeys(s.strip().upper() for s in syms))
    lim = c["companies"]
    if not lim["min"] <= len(syms) <= lim["max"]:
        raise Refused(f"This chart takes {lim['min']} to {lim['max']} companies" if lim["max"] > 1
                      else "This chart shows one company")
    for s in syms:
        if not _TICKER.match(s):
            raise Refused(f"{s!r} is not a ticker")
        try:
            prof = client.profile(s)
        except UnknownSymbol:
            raise Refused(f"{s} is not a symbol we have data for") from None
        if prof["kind"] not in lim["kinds"]:
            what = "companies" if lim["kinds"] == ["stock"] else "funds"
            raise Refused(f"This chart needs {what}: {s} is {'a fund' if prof['kind'] == 'etf' else 'a company'}")
    start = _day(picks.get("start"), "start") or chart.defaults.get("start")
    end = _day(picks.get("end"), "end") or chart.defaults.get("end")
    if start and end and start >= end:
        raise Refused("The start must be before the end")
    if start and start < FIRST_DAY or end and end > LAST_DAY:
        raise Refused(f"Data is available from {FIRST_DAY} to {LAST_DAY}")
    freq = picks.get("freq") or chart.defaults.get("freq")
    if picks.get("freq") and picks["freq"] not in c["frequency"]["choices"]:
        raise Refused("This chart's frequency can't be changed" if not c["frequency"]["choices"]
                      else f"Frequency must be one of {', '.join(c['frequency']['choices'])}")
    return {"symbols": syms, "start": start, "end": end, "freq": freq}
