"""Reference outputs for task 13: what a chart should draw for given picks, computed without the candidate's code.

The reference reads the vendor's SQLite database directly (full history, no cap, no HTTP), builds a fresh chart
for the picks from the templates (list style, so nothing is patched), and runs it with the grader's own copy of
the runtime helpers.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "build"))

import ref_runtime as rt  # noqa: E402
import templates as T  # noqa: E402


class RefData:
    def __init__(self, db: Path):
        self.con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, check_same_thread=False)
        self.profiles = {s: json.loads(j) for s, j in self.con.execute("SELECT symbol, json FROM profiles")}
        self.names = {s: p["name"] for s, p in self.profiles.items()}
        self._hist = lru_cache(maxsize=4096)(self._history)
        self._fin = lru_cache(maxsize=1024)(self._statements)

    def _history(self, sym: str, start: str, end: str) -> tuple:
        return tuple(self.con.execute("SELECT date, close, adj_close FROM prices WHERE symbol = ? AND date >= ? "
                                      "AND date <= ? ORDER BY date", (sym, start, end)))

    def history_rows(self, sym: str, start: str, end: str) -> List[Dict]:
        return [{"date": d, "close": c, "adjClose": a} for d, c, a in self._hist(sym, start, end)]

    def _statements(self, sym: str) -> tuple:
        latest: Dict[str, Dict] = {}
        for r in self.con.execute("SELECT period_end, fiscal_year, fiscal_quarter, revenue, net_income, eps, shares, "
                                  "currency, filed, revision FROM statements WHERE symbol = ?", (sym,)):
            row = {"periodEnd": r[0], "fiscalYear": r[1], "fiscalQuarter": r[2], "revenue": r[3], "netIncome": r[4],
                   "eps": r[5], "shares": r[6], "currency": r[7], "filed": r[8], "revision": r[9]}
            if r[0] not in latest or r[9] > latest[r[0]]["revision"]:
                latest[r[0]] = row
        return tuple(latest[k] for k in sorted(latest))


def resample(points, freq):
    if freq not in ("weekly", "monthly") or not points:
        return list(points)
    out, last = [], None
    for d, v in points:
        day = date.fromisoformat(d)
        key = day.isocalendar()[:2] if freq == "weekly" else (day.year, day.month)
        if key == last:
            out[-1] = (d, v)
        else:
            out.append((d, v))
            last = key
    return out


def load(plan: List[Dict], ref: RefData) -> Dict:
    data: Dict[str, Dict] = {}
    for step in plan:
        syms, name = step.get("symbols") or [], step["as"]
        if step["op"] == "prices":
            f = 2 if step.get("field", "adj") == "adj" else 1
            data[name] = {s: resample([(r[0], r[f]) for r in ref._hist(s, step["start"], step["end"])],
                                      step.get("freq", "daily")) for s in syms}
        elif step["op"] == "profiles":
            data[name] = {s: ref.profiles[s] for s in syms}
        elif step["op"] == "statements":
            lo, hi = step.get("start") or "0000", step.get("end") or "9999"
            data[name] = {s: [r for r in ref._fin(s) if lo <= r["periodEnd"] <= hi] for s in syms}
    return data


def expected(meta: Dict, ref: RefData, symbols: List[str], start: str, end: str, freq: Optional[str]) -> Dict:
    built = T.fresh(meta, ref.names, symbols, start, end, freq)
    params = {"start": start, "end": end, "freq": freq}
    data = load(built["plan"], ref)
    result = rt.run(built["transform"], {"data": data, "params": params}, "result")
    return rt.run(built["chart"], {"result": result, "data": data, "params": params}, "chart")


def _num(v):
    return None if v is None else round(float(v), 4)


def drawn(spec: Dict) -> tuple:
    """What a chart draws, independent of title, subtitle and notes; comparable across implementations."""
    if not isinstance(spec, dict):
        return ("invalid",)
    kind = spec.get("type")
    if kind == "line":
        out = []
        for s in spec.get("series") or []:
            pts = [(str(p[0]), _num(p[1])) for p in s.get("data") or []]
            out.append((str(s.get("name")), len(pts), pts[0] if pts else None, pts[-1] if pts else None,
                        round(sum(v or 0 for _, v in pts), 2)))
        return ("line", tuple(sorted(out, key=repr)))
    if kind == "bar":
        vals = (spec.get("series") or [{}])[0].get("data") or []
        return ("bar", tuple(sorted(zip(map(str, spec.get("categories") or []), map(_num, vals)), key=repr)))
    if kind == "table":
        return ("table", tuple(sorted((tuple([str(r[0])] + [_num(x) for x in r[1:]]) for r in spec.get("rows") or []),
                                      key=repr)))
    return ("unknown", kind)
