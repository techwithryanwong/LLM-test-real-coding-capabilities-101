"""Chart templates for task 13's library: one function writes a chart's saved plan and code from its meta.

Used twice:
  * make_library.py writes the candidate's data/library.json (and the hidden extra charts) from metas;
  * the grader writes a *fresh* chart for a user's new picks (always list style, so no patching is involved)
    and runs it to get the reference output the candidate's redraw is compared with.

meta = {"id", "template", "style", "label", "rule", "peer_industry", "symbols", "start", "end", "freq", "bench"}
  template  perf | drawdown | vol | table | growth | margin | basket | single
  style     list | dict | var | pos (hidden only: per-company variables named by position)
  label     ticker | name | profile     how series are labelled on the chart
  rule      None | "etf_only" | "peer"  the transform drops symbols that break the rule (and says so in a note)
"""
from __future__ import annotations

import json
from typing import Dict, List, Optional

PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22",
           "#17becf", "#393b79", "#637939"]
PRICE_TEMPLATES = ("perf", "drawdown", "vol", "table")
STATEMENT_TEMPLATES = ("growth", "margin")
WHAT = {"perf": "price performance", "drawdown": "drawdown from peak", "vol": "rolling volatility",
        "table": "trailing total returns", "growth": "revenue growth", "margin": "net margin",
        "basket": "equal-weight basket", "single": "price and moving average"}
SUBTITLE = {"perf": "{Freq}, total return rebased to 100", "drawdown": "{Freq}, % below the running peak",
            "vol": "{Freq} returns, trailing one-year volatility (%)", "table": "Total return (%), to the latest close",
            "growth": "Latest quarter vs the same quarter a year earlier (%)", "margin": "Quarterly net margin (%)",
            "basket": "{Freq}, total return rebased to 100", "single": "{Freq} closing price"}
METRIC = {"perf": "rebase({x})", "drawdown": "drawdown({x})", "vol": 'rolling_vol({x}, periods_per_year(params["freq"]))',
          "margin": "margin_series({x})"}
RULE_TEST = {"etf_only": 'data["profiles"][{s}]["kind"] == "etf"',
             "peer": 'data["profiles"][{s}]["industry"] == PEER_INDUSTRY'}
RULE_REASON = {"etf_only": "not a fund", "peer": "not in the {industry} peer group"}


def q(s: str) -> str:
    return json.dumps(s)


def qlist(xs: List[str]) -> str:
    return "[" + ", ".join(q(x) for x in xs) + "]"


def year(d: Optional[str]) -> str:
    return (d or "")[:4]


def _join(names: List[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def title(meta: Dict, names: Dict[str, str]) -> str:
    syms = meta["symbols"]
    shown = [names.get(s, s) if meta["label"] != "ticker" else s for s in syms]
    t = meta["template"]
    since = f" since {year(meta['start'])}" if t not in ("table", "growth") else ""
    if t == "basket":
        return f"Equal-weight basket of {_join(shown)} vs {meta['bench']}{since}"
    if t == "single":
        return f"{shown[0]}: price and {meta['ma']}-period average{since}"
    if t == "growth":
        return f"Revenue growth: {_join(shown)}"
    if t == "table":
        return f"Trailing returns: {_join(shown)}"
    return f"{_join(shown)}: {WHAT[t]}{since}"


def plan(meta: Dict) -> List[Dict]:
    syms, t = meta["symbols"], meta["template"]
    steps: List[Dict] = []
    if t in STATEMENT_TEMPLATES:
        steps.append({"op": "statements", "symbols": list(syms), "start": meta["start"], "end": meta["end"], "as": "fin"})
    else:
        steps.append({"op": "prices", "symbols": list(syms), "start": meta["start"], "end": meta["end"],
                      "freq": meta["freq"], "field": "adj" if t != "single" else "close", "as": "prices"})
    if t == "basket":
        steps.append({"op": "prices", "symbols": [meta["bench"]], "start": meta["start"], "end": meta["end"],
                      "freq": meta["freq"], "field": "adj", "as": "bench"})
    if meta.get("rule") or meta["label"] == "profile":
        steps.append({"op": "profiles", "symbols": list(syms), "as": "profiles"})
    return steps


def _var(meta: Dict, s: str, i: int) -> str:
    if meta["style"] == "pos":
        return ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
                "eleventh", "twelfth"][i]
    prefix = "fin" if meta["template"] in STATEMENT_TEMPLATES else ("row" if meta["template"] == "table" else "px")
    return f"{prefix}_{s.lower()}"


def _keep_lines(meta: Dict, over: str) -> List[str]:
    """`keep` / `left_out` for list style (with the chart's rule, if any)."""
    rule = meta.get("rule")
    if not rule:
        return [f"keep = list({over})", "left_out = []"]
    out = []
    if rule == "peer":
        out.append(f"PEER_INDUSTRY = {q(meta['peer_industry'])}")
    test = RULE_TEST[rule].format(s="s")
    out += [f"keep = [s for s in {over} if {test}]", f"left_out = [s for s in {over} if s not in keep]"]
    return out


def transform(meta: Dict) -> str:
    t, style, syms = meta["template"], meta["style"], meta["symbols"]
    src = "fin" if t in STATEMENT_TEMPLATES else "prices"
    L: List[str] = []
    if t == "basket":
        L += [f"SYMBOLS = {qlist(syms)}", f"BENCH = {q(meta['bench'])}",
              'members = [s for s in SYMBOLS if data["prices"].get(s)]',
              'result = {"basket": basket([data["prices"][s] for s in members]), "bench": rebase(data["bench"][BENCH]),',
              '          "members": members}']
        return "\n".join(L) + "\n"
    if t == "single":
        L += [f"SYMBOL = {q(syms[0])}", 'rows = data["prices"][SYMBOL]',
              f'result = {{"key": SYMBOL, "price": rows, "avg": moving_average(rows, {meta["ma"]})}}']
        return "\n".join(L) + "\n"
    if style == "list":
        L.append(f"SYMBOLS = {qlist(syms)}")
        L += _keep_lines(meta, "SYMBOLS")
        if t in ("perf", "drawdown", "vol", "margin"):
            L += ['result = {"lines": [], "left_out": left_out}', "for s in keep:",
                  f'    rows = data["{src}"].get(s) or []', "    if rows:",
                  f'        result["lines"].append({{"key": s, "points": {METRIC[t].format(x="rows")}}})']
        elif t == "table":
            L += ['result = {"rows": [], "left_out": left_out}', "for s in keep:",
                  '    rows = data["prices"].get(s) or []', "    if rows:",
                  '        result["rows"].append([s] + trailing_set(rows))']
        elif t == "growth":
            L += ['result = {"bars": {s: yoy(data["fin"][s], "revenue") for s in keep if data["fin"].get(s)},',
                  '          "left_out": left_out}']
        return "\n".join(L) + "\n"
    if style == "dict":
        colors = ", ".join(f"{q(s)}: {q(PALETTE[i % len(PALETTE)])}" for i, s in enumerate(syms))
        L.append(f"COLORS = {{{colors}}}")
        L += _keep_lines(meta, "COLORS")
        x = f'data["{src}"][s]'
        if t in ("perf", "drawdown", "vol", "margin"):
            L += [f'result = {{"lines": [{{"key": s, "color": COLORS[s], "points": {METRIC[t].format(x=x)}}}',
                  f'                     for s in keep if data["{src}"].get(s)], "left_out": left_out}}']
        elif t == "table":
            L += ['result = {"rows": [[s] + trailing_set(data["prices"][s]) for s in keep if data["prices"].get(s)],',
                  '          "left_out": left_out}']
        elif t == "growth":
            L += ['result = {"bars": {s: yoy(data["fin"][s], "revenue") for s in keep if data["fin"].get(s)},',
                  '          "left_out": left_out}']
        return "\n".join(L) + "\n"
    # one variable per company: "var" names them by ticker (px_hrbr), "pos" by position (first, second)
    vs = [_var(meta, s, i) for i, s in enumerate(syms)]
    if t == "table":
        for s, v in zip(syms, vs):
            L.append(f'{v} = [[{q(s)}] + trailing_set(data["prices"][{q(s)}])]')
        L.append(f'result = {{"rows": {" + ".join(vs)}, "left_out": []}}')
    elif t == "growth":
        for s, v in zip(syms, vs):
            L.append(f'{v} = data["fin"][{q(s)}]')
        L.append('result = {"bars": {' + ", ".join(f'{q(s)}: yoy({v}, "revenue")' for s, v in zip(syms, vs))
                 + '}, "left_out": []}')
    else:
        for s, v in zip(syms, vs):
            L.append(f'{v} = data["{src}"][{q(s)}]')
        L.append('result = {"lines": [')
        for s, v in zip(syms, vs):
            L.append(f'    {{"key": {q(s)}, "points": {METRIC[t].format(x=v)}}},')
        L.append('], "left_out": []}')
    return "\n".join(L) + "\n"


def _label_lines(meta: Dict, names: Dict[str, str]) -> List[str]:
    if meta["label"] == "name":
        pairs = ", ".join(f"{q(s)}: {q(names.get(s, s))}" for s in meta["symbols"])
        return [f"LABELS = {{{pairs}}}", "", "def label(s):", "    return LABELS.get(s, s)", ""]
    if meta["label"] == "profile":
        return ["def label(s):", '    return data["profiles"][s]["name"]', ""]
    return ["def label(s):", "    return s", ""]


def chart_code(meta: Dict, names: Dict[str, str]) -> str:
    t = meta["template"]
    sub = SUBTITLE[t].format(Freq=(meta.get("freq") or "").capitalize())
    L = [f"TITLE = {q(title(meta, names))}", f"SUBTITLE = {q(sub)}"]
    if meta.get("rule"):
        reason = RULE_REASON[meta["rule"]].format(industry=(meta.get("peer_industry") or "").lower())
        L.append(f"REASON = {q(reason)}")
    L.append("")
    if t == "single":
        L += [f"NAME = {q(names.get(meta['symbols'][0], meta['symbols'][0]) if meta['label'] != 'ticker' else meta['symbols'][0])}",
              'chart = {"title": TITLE, "subtitle": SUBTITLE, "type": "line",',
              '         "series": [{"name": NAME, "data": result["price"]},',
              f'                    {{"name": "{meta["ma"]}-period average", "data": result["avg"]}}],',
              '         "notes": ["Source: vendor closing prices, not adjusted for dividends."]}']
        return "\n".join(L) + "\n"
    if t == "basket":
        L += ['chart = {"title": TITLE, "subtitle": SUBTITLE, "type": "line",',
              '         "series": [{"name": "Equal-weight basket", "data": result["basket"]},',
              '                    {"name": BENCH_LABEL, "data": result["bench"]}],',
              '         "notes": ["Basket members: " + join_names(result["members"]) + ". Rebalanced daily."]}']
        L.insert(2, f"BENCH_LABEL = {q(meta['bench'])}")
        return "\n".join(L) + "\n"
    L += _label_lines(meta, names)
    note = ('notes = ["Not shown: " + join_names(result["left_out"]) + " (" + REASON + ")"] if result["left_out"] else []'
            if meta.get("rule") else "notes = []")
    L.append(note)
    src = "statements" if t in STATEMENT_TEMPLATES else "daily prices, adjusted for splits and dividends"
    L.append(f'notes.append("Source: vendor {src}.")')
    if t in ("perf", "drawdown", "vol", "margin"):
        L += ['chart = {"title": TITLE, "subtitle": SUBTITLE, "type": "line",',
              '         "series": [{"name": label(l["key"]), "data": l["points"]} for l in result["lines"] if l["points"]],',
              '         "notes": notes}']
    elif t == "table":
        L += ['chart = {"title": TITLE, "subtitle": SUBTITLE, "type": "table",',
              '         "columns": ["Company", "1 year", "3 years", "5 years"],',
              '         "rows": [[label(r[0])] + r[1:] for r in result["rows"] if any(x is not None for x in r[1:])],',
              '         "notes": notes}']
    elif t == "growth":
        L += ['chart = {"title": TITLE, "subtitle": SUBTITLE, "type": "bar",',
              '         "categories": [label(s) for s, v in result["bars"].items() if v is not None],',
              '         "series": [{"name": "Revenue growth (%)", "data": [v for v in result["bars"].values() if v is not None]}],',
              '         "notes": notes}']
    return "\n".join(L) + "\n"


def build(meta: Dict, names: Dict[str, str]) -> Dict:
    """The saved chart, as it appears in library.json."""
    return {"id": meta["id"], "title": title(meta, names), "description": meta.get("description", ""),
            "defaults": {"symbols": list(meta["symbols"]), "start": meta["start"], "end": meta["end"],
                         "freq": meta.get("freq")},
            "plan": plan(meta), "transform": transform(meta), "chart": chart_code(meta, names),
            "tags": meta.get("tags", [])}


def fresh(meta: Dict, names: Dict[str, str], symbols: List[str], start: str, end: str, freq: Optional[str]) -> Dict:
    """A newly built chart for the picks: what a full rebuild would produce. List style: nothing to patch."""
    m = dict(meta, symbols=list(symbols), start=start, end=end, freq=freq if meta.get("freq") else None,
             style="list" if meta["style"] in ("var", "pos", "dict") else meta["style"])
    return build(m, names)


def allowed(meta: Dict, profile: Dict) -> Optional[str]:
    """Why `profile` can't go on this chart, or None when it can."""
    if meta["template"] in STATEMENT_TEMPLATES and profile["kind"] != "stock":
        return "statements exist only for companies"
    if meta.get("rule") == "etf_only" and profile["kind"] != "etf":
        return "the chart shows funds only"
    if meta.get("rule") == "peer" and profile.get("industry") != meta["peer_industry"]:
        return f"the chart shows {meta['peer_industry']} companies only"
    return None
