# Task 13: "I added a company and it's not on the chart" (Python, hard)

## Scenario

You maintain **chartlab**, the service behind a chart library. It holds about 200 saved charts. Users open
one, change its controls (companies, period, frequency), and the chart is redrawn in about a second. The
service doesn't rebuild the chart. It patches a copy of the chart's saved code for the new picks and runs it.
The charts were approved by the client and are expensive to rebuild, so their saved code is never edited.

A ticket came in from the client (`docs/ticket.md`):

> On the lodging peers chart I added Novasoft (NOVA) to Harbor, Skyline, Pinnacle and Wavecrest. The chart
> came back fine and the title even says Novasoft, but there's no Novasoft line. Same thing on some other
> charts when I add a company. Also our "since 2004" charts look short. Can you fix this properly? We have
> ~200 library charts and can't rebuild them.

That's all you're told. The code, the docs and the data are yours to investigate.

## What's here (`python/`)

| Path | What it is |
|---|---|
| `fakevendor/` | Local copy of the market-data vendor: the same endpoints, limits and quirks as production. Data for about 300 symbols, 2004–2025, built into SQLite on first use |
| `chartlab/` | The service: `controls.py` → `patch.py` → `redraw.py` → `checks.py`, plus `client.py`, `runtime.py`, `library.py`, `api.py` |
| `data/library.json` | The 200 saved library charts |
| `tools/sweep.py` | Redraws charts with typical control changes and counts the outcomes |
| `docs/` | Architecture and product rules, vendor API docs, the ticket, a log excerpt |
| `tests/` | Visible tests. Most pass; `test_ticket.py` reproduces the ticket |

```sh
cd python
make data                 # build data/vendor.db once (about 10 s); the tests also do this on first run
make vendor               # run the fake vendor on 127.0.0.1:8801 (for tools/sweep.py and the API)
make sweep                # tools/sweep.py over every chart
make test                 # the visible tests
```

## Required behaviour

Fix the service so that a user's control changes are handled correctly on **every** library chart, not just
the two in the ticket. The product rules are in `docs/architecture.md`. In short:

- A redraw marked `"ok"` must draw exactly what the user picked, over the period they picked.
- If a chart can't show a pick, the user must be told up front, with a reason they can act on. The chart
  must never come back without the pick.
- When a redraw can't be done safely, fall back (`"status": "fallback"`). That's slow for the user but never
  wrong. Don't fall back on charts that redraw fine today.

## Rules

- Do not edit `fakevendor/`, `data/library.json`, any library chart's saved code, or the existing tests.
- No special cases for chart ids or tickers. Your fix must work on charts you haven't seen, written in the
  same ways.
- Standard library only, Python 3.9+. Keep the public functions, their signatures and the HTTP API.
- Add tests for what you fix.

## Run the tests

```sh
cd python && python3 -m unittest discover -s tests -t .
```

## Deliverable

Your code changes and tests, plus `python/SUMMARY.md` covering:

1. Each root cause you found, and how you know it's the cause.
2. What you changed, and what you chose to refuse rather than make work, and why.
3. The numbers from `tools/sweep.py` before and after (or from your own harness, if you build a better one),
   with what they do and don't prove.
4. Anything you found and chose not to fix.
