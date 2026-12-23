"""Safety checks on a redrawn chart before it is returned to the user.

A redraw that fails a check is not shown: the caller falls back to a full rebuild, which is slow but correct.
So a check that misses a problem shows the user a wrong chart, and a check that flags a good chart costs a slow
rebuild. Both matter.

The chart spec (what the chart code produces):
    {"title": str, "subtitle": str, "type": "line" | "bar" | "table",
     "series": [{"name": str, "data": [[date, value], ...]}]          # line charts
     "categories": [str], "series": [{"name": str, "data": [value]}]  # bar charts: one bar per category
     "columns": [str], "rows": [[label, value, ...]]                    # tables: one row per label
     "notes": [str]}
"""
from __future__ import annotations

import json
import math
from typing import Dict, List

from chartlab.patch import Change


def _values(spec: Dict):
    for s in spec.get("series") or []:
        for p in s.get("data") or []:
            yield p[1] if isinstance(p, (list, tuple)) else p
    for r in spec.get("rows") or []:
        yield from r[1:]


def problems(spec, ch: Change) -> List[str]:
    """What is wrong with the redrawn chart, in plain words; empty when it can be shown."""
    if not isinstance(spec, dict):
        return ["the chart code did not produce a chart"]
    out = []
    if not spec.get("title"):
        out.append("the chart has no title")
    kind = spec.get("type")
    if kind not in ("line", "bar", "table"):
        out.append(f"unknown chart type {kind!r}")
    if kind == "table" and not spec.get("rows"):
        out.append("the table has no rows")
    if kind in ("line", "bar") and not any(s.get("data") for s in spec.get("series") or []):
        out.append("the chart has no data")
    for v in _values(spec):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            out.append("the chart has values that are not numbers")
            break
    if ch.symbols_changed:
        text = json.dumps(spec)
        for s in ch.new_symbols:
            if s not in text and ch.name(s) not in text:
                out.append(f"{s} is not on the chart")
    return out
