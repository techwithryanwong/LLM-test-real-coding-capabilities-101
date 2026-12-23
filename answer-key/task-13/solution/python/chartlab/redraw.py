"""Redraw a library chart with a user's picks, without rebuilding it.

    redraw(chart, picks, client)  -> {"status": "ok", "chart": spec, "code": {...}, "report": {...}}
                                     {"status": "refused", "message": ...}   the picks can't go on this chart
                                     {"status": "fallback", "reason": ...}   can't redraw safely: rebuild instead
    render(chart, client)         -> the chart spec with its saved defaults (no patching)

A fallback is slow for the user (a full rebuild takes minutes) but never wrong. An "ok" must be right.
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List

from chartlab import checks, controls, runtime
from chartlab.client import Client, VendorError
from chartlab.patch import Change, NotPatchable, patch


def resample(points: List, freq: str) -> List:
    """Keep the last observation of each week or month (daily: unchanged)."""
    if freq not in ("weekly", "monthly") or not points:
        return list(points)
    out, last_key = [], None
    for d, v in points:
        day = date.fromisoformat(d)
        key = day.isocalendar()[:2] if freq == "weekly" else (day.year, day.month)
        if key == last_key:
            out[-1] = (d, v)
        else:
            out.append((d, v))
            last_key = key
    return out


def load_data(plan: List[Dict], client: Client) -> Dict:
    """Run the plan's data steps; returns {step "as": {symbol: data}}."""
    data: Dict[str, Dict] = {}
    for step in plan:
        op, syms, name = step["op"], step.get("symbols") or [], step["as"]
        if op == "prices":
            field = "adjClose" if step.get("field", "adj") == "adj" else "close"
            data[name] = {s: resample([(r["date"], r[field]) for r in client.history(s, step["start"], step["end"])],
                                      step.get("freq", "daily")) for s in syms}
        elif op == "profiles":
            data[name] = {s: client.profile(s) for s in syms}
        elif op == "statements":
            lo, hi = step.get("start") or "0000", step.get("end") or "9999"
            data[name] = {s: [r for r in client.statements(s) if lo <= r["periodEnd"] <= hi] for s in syms}
        else:
            raise ValueError(f"unknown plan step {op!r}")
    return data


def _execute(plan: List[Dict], transform: str, chart_code: str, params: Dict, client: Client, with_data=False):
    data = load_data(plan, client)
    result = runtime.run(transform, {"data": data, "params": params}, "result")
    spec = runtime.run(chart_code, {"result": result, "data": data, "params": params}, "chart")
    return (spec, data) if with_data else spec


def render(chart, client: Client) -> Dict:
    d = chart.defaults
    return _execute(chart.plan, chart.transform, chart.chart,
                    {"start": d.get("start"), "end": d.get("end"), "freq": d.get("freq")}, client)


def redraw(chart, picks: Dict, client: Client) -> Dict:
    try:
        p = controls.validate(chart, picks, client)
    except controls.Refused as e:
        return {"status": "refused", "message": str(e)}
    d = chart.defaults
    try:
        names = {s: client.profile(s).get("name", s) for s in dict.fromkeys(chart.symbols + p["symbols"])}
    except VendorError as e:
        return {"status": "fallback", "reason": f"vendor: {e}"}
    ch = Change(old_symbols=chart.symbols, new_symbols=p["symbols"], names=names,
                old_start=d.get("start"), new_start=p["start"], old_end=d.get("end"), new_end=p["end"],
                old_freq=d.get("freq"), new_freq=p["freq"])
    try:
        patched = patch(chart, ch)
    except NotPatchable as e:
        return {"status": "fallback", "reason": f"not patchable: {e}"}
    try:
        spec, data = _execute(patched.plan, patched.transform, patched.chart,
                              {"start": p["start"], "end": p["end"], "freq": p["freq"]}, client, with_data=True)
    except runtime.StepFailed as e:
        return {"status": "fallback", "reason": f"step failed: {e}"}
    except VendorError as e:
        return {"status": "fallback", "reason": f"vendor: {e}"}
    bad = checks.problems(spec, ch, data)
    if bad:
        return {"status": "fallback", "reason": "; ".join(bad)}
    return {"status": "ok", "chart": spec, "report": patched.report,
            "code": {"plan": patched.plan, "transform": patched.transform, "chart": patched.chart}}
