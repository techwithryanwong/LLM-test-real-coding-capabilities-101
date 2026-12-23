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

import math
from typing import Dict, List, Optional

from chartlab.patch import Change


def _values(spec: Dict):
    for s in spec.get("series") or []:
        for p in s.get("data") or []:
            yield p[1] if isinstance(p, (list, tuple)) else p
    for r in spec.get("rows") or []:
        yield from r[1:]


def problems(spec, ch: Change, data: Optional[Dict] = None) -> List[str]:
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
        out += missing_companies(spec, ch, data)
    return out


def drawn_labels(spec: Dict) -> List[str]:
    """The labels the chart actually draws: series names, bar categories, table row labels.

    Not the title, subtitle or notes: the patcher rewrites those for the new companies whether or not the
    company made it onto the chart, so text there proves nothing."""
    labels = [str(s.get("name")) for s in spec.get("series") or [] if s.get("data")]
    labels += [str(c) for c in spec.get("categories") or []]
    labels += [str(r[0]) for r in spec.get("rows") or [] if r]
    return labels


def _has_data(sym: str, data: Optional[Dict]) -> bool:
    if data is None:
        return True
    return any(bool(step.get(sym)) for step in data.values() if isinstance(step, dict))


def missing_companies(spec: Dict, ch: Change, data: Optional[Dict] = None) -> List[str]:
    """New companies that have data but are not drawn.

    Charts that don't draw companies one by one (a basket line, say) draw none of them, so there is nothing to
    compare and the check stays quiet. We decide that from the companies the user kept: if most of those are
    drawn, the chart draws its companies, and every new one with data must be drawn too. (Deciding from "is any
    new company drawn" breaks on a basket whose benchmark fund the user also picked.)"""
    labels = set(drawn_labels(spec))
    is_drawn = lambda s: s in labels or ch.name(s) in labels
    drawn = [s for s in ch.new_symbols if is_drawn(s)]
    anchors = ch.kept or ch.new_symbols
    if 2 * sum(1 for s in anchors if is_drawn(s)) <= len(anchors):
        return []
    missing = [s for s in ch.new_symbols if s not in drawn and _has_data(s, data)]
    return [f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} not drawn on the chart"] if missing else []
