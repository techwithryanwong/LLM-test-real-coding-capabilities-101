"""Redraw a sample of library charts with typical control changes and count the outcomes.

    python3 tools/sweep.py                    # every chart, every change
    python3 tools/sweep.py --charts 40 --seed 7 --out sweep.jsonl

Needs the vendor running (python3 -m fakevendor). Prints how many redraws came back ok / refused / fallback /
error, per change. It only reports what redraw() returned: it does not judge whether an "ok" chart is right.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chartlab import library, redraw  # noqa: E402
from chartlab.client import Client  # noqa: E402


def changes(chart, universe, rng):
    syms = chart.symbols
    stocks = [p for p in universe if p["kind"] == "stock" and p["symbol"] not in syms]
    funds = [p for p in universe if p["kind"] == "etf" and p["symbol"] not in syms]
    other = rng.choice(stocks)["symbol"]
    fund = rng.choice(funds)["symbol"]
    out = {"swap_one": {"symbols": syms[:-1] + [other]}, "add_company": {"symbols": syms + [other]},
           "add_fund": {"symbols": syms + [fund]}, "last_2y": {"start": "2024-01-02"},
           "from_2004": {"start": "2004-01-02"}, "to_monthly": {"freq": "monthly"}}
    if len(syms) > 1:
        out["drop_one"] = {"symbols": syms[:-1]}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--charts", type=int, default=0, help="sample this many charts (0 = all)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", help="write one JSON line per redraw here")
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    client = Client()
    charts = list(library.load().values())
    if a.charts:
        charts = rng.sample(charts, min(a.charts, len(charts)))
    universe = client.symbols()
    by_change, total = defaultdict(Counter), Counter()
    out = open(a.out, "w") if a.out else None
    t0 = time.time()
    for chart in charts:
        for name, picks in changes(chart, universe, rng).items():
            try:
                r = redraw.redraw(chart, picks, client)
                status = r["status"]
            except Exception as e:  # a crash is a finding, not a reason to stop the sweep
                r, status = {"error": f"{type(e).__name__}: {e}"}, "error"
            by_change[name][status] += 1
            total[status] += 1
            if out:
                out.write(json.dumps({"chart": chart.id, "change": name, "picks": picks, "status": status,
                                      "reason": r.get("reason") or r.get("message") or r.get("error"),
                                      "series": [s.get("name") for s in (r.get("chart") or {}).get("series") or []]})
                          + "\n")
    if out:
        out.close()
    n = sum(total.values())
    print(f"{n} redraws on {len(charts)} charts in {time.time() - t0:.0f}s, {client.calls} vendor calls")
    for name in sorted(by_change):
        c = by_change[name]
        print(f"  {name:12s} " + "  ".join(f"{k} {c[k]}" for k in ("ok", "refused", "fallback", "error")))
    print("  total        " + "  ".join(f"{k} {total[k]} ({100 * total[k] / max(1, n):.0f}%)"
                                      for k in ("ok", "refused", "fallback", "error")))


if __name__ == "__main__":
    main()
