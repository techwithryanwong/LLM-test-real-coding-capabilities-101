"""Write task 13's chart library from templates (deterministic).

    python3 answer-key/task-13/build/make_library.py

Writes
  test/tasks/13-chart-controls-incident/python/data/library.json   the candidate's 200 library charts
  answer-key/task-13/grader/python/data/meta.json                  what each visible chart is (template, style, rule)
  answer-key/task-13/grader/python/data/hidden_library.json        30 extra charts in a style the candidate never sees
  answer-key/task-13/grader/python/data/hidden_meta.json
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TASK = ROOT / "test" / "tasks" / "13-chart-controls-incident" / "python"
GRADER_DATA = ROOT / "answer-key" / "task-13" / "grader" / "python" / "data"
sys.path.insert(0, str(TASK))
sys.path.insert(0, str(HERE))

from fakevendor import data as vendor  # noqa: E402
import templates as T  # noqa: E402

PROFILES = {p["symbol"]: p for p in vendor.universe()}
NAMES = {s: p["name"] for s, p in PROFILES.items()}
SECTOR_FUND = {"Technology": "TECF", "Financial Services": "FINF", "Healthcare": "HLTF", "Energy": "ENRF",
               "Industrials": "INDF", "Utilities": "UTLF", "Consumer Cyclical": "CYCF", "Consumer Defensive": "DEFF",
               "Real Estate": "REIF"}
ETF_GROUPS = [["TECF", "FINF", "HLTF", "ENRF"], ["TBND", "CBND", "HYLD", "SHRT"], ["BRDM", "SMCP", "INTL", "EMKT"],
              ["GOLD", "SLVR", "TBND"], ["CYCF", "DEFF", "UTLF", "REIF"], ["INDF", "ENRF", "BRDM"],
              ["LGCP", "SMCP", "TBND", "GOLD"], ["HLTF", "UTLF", "DEFF"]]
STARTS = ["2004-01-02", "2004-01-02", "2010-01-04", "2015-01-02", "2018-01-02", "2020-01-02"]
END = "2025-12-31"
MA = {"daily": 200, "weekly": 40, "monthly": 10}


def industry_members(industry):
    return [s for s, p in PROFILES.items() if p.get("industry") == industry and p["kind"] == "stock"]


def stock_group(rng, industry=None):
    if industry is None:
        industry = rng.choice([i for _, i, _ in vendor.INDUSTRIES])
    pool = industry_members(industry)
    n = rng.randint(3, min(6, len(pool)))
    return rng.sample(pool, n), industry


def mixed_group(rng):
    syms, ind = stock_group(rng)
    sector = PROFILES[syms[0]]["sector"]
    fund = SECTOR_FUND.get(sector, "BRDM")
    return syms[:4] + [fund], None


def cross_group(rng):
    pool = [s for s, p in PROFILES.items() if p["kind"] == "stock"]
    return rng.sample(pool, rng.randint(3, 5)), None


def pick_group(rng, template, rule):
    if rule == "etf_only":
        return list(rng.choice(ETF_GROUPS)), None
    if rule == "peer":
        return stock_group(rng)
    if template in T.STATEMENT_TEMPLATES or template == "basket":
        return (stock_group(rng) if rng.random() < 0.75 else cross_group(rng))
    r = rng.random()
    if r < 0.55:
        return stock_group(rng)
    if r < 0.7:
        return mixed_group(rng)
    if r < 0.85:
        return list(rng.choice(ETF_GROUPS)), None
    return cross_group(rng)


def make_meta(rng, i, template, style, hidden=False):
    rule = None
    if style in ("list", "dict") and template in T.PRICE_TEMPLATES:
        r = rng.random()
        rule = "peer" if r < 0.2 else ("etf_only" if r < 0.36 else None)
    syms, industry = pick_group(rng, template, rule)
    if template == "single":
        syms = [rng.choice([s for s, p in PROFILES.items() if p["kind"] == "stock"])]
    label = rng.choices(["ticker", "name", "profile"], [0.4, 0.4, 0.2])[0]
    if rule == "etf_only" and label == "name":
        label = "ticker"
    if template in T.STATEMENT_TEMPLATES:
        start, freq = rng.choice(["2015-01-01", "2018-01-01", "2019-01-01", "2004-01-01"]), None
    elif template == "table":
        start, freq = rng.choice(["2004-01-02", "2012-01-03", "2015-01-02"]), rng.choice(["daily", "weekly"])
    else:
        start, freq = rng.choice(STARTS), rng.choices(["daily", "weekly", "monthly"], [0.2, 0.5, 0.3])[0]
    meta = {"id": ("h" if hidden else "c") + f"{i:03d}", "template": template, "style": style, "label": label,
            "rule": rule, "peer_industry": industry if rule == "peer" else None, "symbols": syms, "start": start,
            "end": END, "freq": freq, "tags": ["approved"]}
    if template == "basket":
        sector = PROFILES[syms[0]]["sector"]
        meta["bench"] = rng.choice([SECTOR_FUND.get(sector, "BRDM"), "BRDM"])
    if template == "single":
        meta["ma"] = MA[freq]
    meta["description"] = f"{T.WHAT[template].capitalize()} for {', '.join(syms)}"
    return meta


# How many charts of each template, and the share of each code style
PLAN = [("perf", 48), ("drawdown", 24), ("vol", 20), ("table", 24), ("growth", 24), ("margin", 20), ("basket", 20),
        ("single", 20)]
STYLE_WEIGHTS = {"list": 0.33, "dict": 0.25, "var": 0.42}


def visible_metas():
    rng = random.Random(1313)
    metas = []
    # the two charts in the ticket
    metas.append({"id": "c001", "template": "perf", "style": "list", "label": "name", "rule": "peer",
                  "peer_industry": "Lodging", "symbols": ["HRBR", "SKYL", "PNTH", "WAVE"], "start": "2004-01-02",
                  "end": END, "freq": "weekly", "tags": ["approved"],
                  "description": "Peer performance: lodging companies since 2004"})
    metas.append({"id": "c002", "template": "perf", "style": "var", "label": "name", "rule": None, "peer_industry": None,
                  "symbols": ["NOVA", "CODX", "BYTE", "STAK"], "start": "2010-01-04", "end": END, "freq": "weekly",
                  "tags": ["approved"], "description": "Software names: price performance since 2010"})
    i = 3
    for template, n in PLAN:
        n -= sum(1 for m in metas if m["template"] == template)
        for _ in range(n):
            if template in ("basket", "single"):
                style = "list"
            else:
                style = rng.choices(list(STYLE_WEIGHTS), list(STYLE_WEIGHTS.values()))[0]
            metas.append(make_meta(rng, i, template, style))
            i += 1
    return metas


def hidden_metas():
    rng = random.Random(4242)
    out = []
    for i in range(1, 31):
        template = rng.choice(["perf", "drawdown", "vol", "table", "growth", "margin"])
        out.append(make_meta(rng, i, template, "pos", hidden=True))
    return out


def main():
    vis, hid = visible_metas(), hidden_metas()
    (TASK / "data").mkdir(parents=True, exist_ok=True)
    GRADER_DATA.mkdir(parents=True, exist_ok=True)
    lib = {"version": 1, "charts": [T.build(m, NAMES) for m in vis]}
    (TASK / "data" / "library.json").write_text(json.dumps(lib, indent=1) + "\n")
    (GRADER_DATA / "meta.json").write_text(json.dumps(vis, indent=1) + "\n")
    (GRADER_DATA / "hidden_library.json").write_text(
        json.dumps({"version": 1, "charts": [T.build(m, NAMES) for m in hid]}, indent=1) + "\n")
    (GRADER_DATA / "hidden_meta.json").write_text(json.dumps(hid, indent=1) + "\n")
    from collections import Counter
    print(len(vis), "visible", Counter((m["template"], m["style"]) for m in vis).most_common(6))
    print("rules", Counter(m["rule"] for m in vis), "starts 2004", sum(m["start"].startswith("2004") for m in vis))


if __name__ == "__main__":
    main()
