"""Saved chart code samples (what the chart generator wrote for the original request)."""

MOMENTUM = '''
TICKERS = ["AAA", "BBB", "CCC"]
COLORS = {"AAA": "#1f77b4", "BBB": "#ff7f0e", "CCC": "#2ca02c"}


def build(prices):
    rows = []
    for t in TICKERS:
        rows.append({"name": t, "color": COLORS[t], "last": prices[t][-1]})
    return {"title": "Price momentum: AAA, BBB, CCC", "rows": rows,
            "note": f"{len(TICKERS)} companies; AAAX and the aaa fund are excluded"}
'''

BENCHMARK_LOGIC = '''
TICKERS = ["AAA", "BBB", "SPX"]


def build(prices):
    out = []
    for t in TICKERS:
        style = "dashed" if t == "SPX" else "solid"
        out.append({"name": t, "style": style, "last": prices[t][-1]})
    return {"title": "Versus the index", "rows": out}
'''

LIST_ONLY = '''
SYMBOLS = ["AAA", "BBB"]


def build(prices):
    return {"title": "AAA vs BBB", "rows": [{"name": s, "last": prices[s][-1]} for s in SYMBOLS]}
'''
