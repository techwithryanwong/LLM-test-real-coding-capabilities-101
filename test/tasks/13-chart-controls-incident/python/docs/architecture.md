# chartlab architecture

## What it does

The library has about 200 saved charts. Each was built once by the chart builder (an expensive, slow process
that writes Python code), reviewed and approved by the client, and saved to `data/library.json`. Users open a
chart and change its **controls**: the companies (tickers), the period (start and end) and, on time series,
the frequency (daily, weekly or monthly). The chart has to redraw in about a second, so it is not rebuilt.
chartlab patches a copy of the saved code for the new picks and runs it.

## A saved chart

```json
{
  "id": "c001",
  "defaults": {"symbols": ["HRBR", "SKYL"], "start": "2004-01-02", "end": "2025-12-31", "freq": "weekly"},
  "plan": [{"op": "prices", "symbols": ["HRBR", "SKYL"], "start": "2004-01-02", "end": "2025-12-31",
            "freq": "weekly", "field": "adj", "as": "prices"}],
  "transform": "…Python that reads `data` and sets `result`…",
  "chart": "…Python that reads `result` and sets `chart` (the spec the web app draws)…"
}
```

The plan steps are:
- `prices`: daily history per symbol, resampled to `freq`, as `(date, value)` pairs;
- `profiles`: each symbol's profile;
- `statements`: quarterly income statements, latest revision of each quarter.

The saved code was generated, so it comes in a few styles: lists of tickers, dicts keyed by ticker, one
variable per company, filters on the profile, and so on. Look at `data/library.json` to see them.

## A redraw (`redraw.redraw(chart, picks, client)`)

1. **controls.validate**: are the picks allowed on this chart? If not, return `refused` with a message.
2. **patch.patch**: rewrite a copy of the plan and code for the new picks (`Change` describes the change).
   If that can't be done safely, raise `NotPatchable`, and the result is `fallback`.
3. **load_data** and **runtime.run**: load the data for the patched plan, then run the transform and the
   chart code.
4. **checks.problems**: anything wrong with the finished chart gives `fallback`.
5. Otherwise the result is `ok`, with the chart spec.

`fallback` means the web app queues a full rebuild by the chart builder. It takes about three minutes and
costs real money per chart, but the result is right. So:

## Product rules

1. **An `ok` chart is exactly what the user asked for.** Every company they picked that has data in the period
   is drawn. Nothing they removed is drawn. The data covers the period they picked.
2. **Never show a chart that silently leaves out a pick.** If the chart can't show something, the controls
   refuse it up front, with a reason the user can act on (for example "this chart compares lodging companies
   only"). Don't return a chart with a footnote instead.
3. **Saved charts are never edited or rebuilt** to make a pick fit. The client approved them as they are.
4. **Fallbacks are a safety net, not a fix.** Every fallback is a slow, paid rebuild. A change that sends charts
   which redraw fine today to the fallback is a regression.

## Running it

- `python3 -m fakevendor`: the vendor on :8801 (see `docs/vendor-api.md`). Environment variables can loosen
  its rate limit locally.
- `python3 -m chartlab.api`: the API on :8802.
- `python3 tools/sweep.py`: redraw the library with typical changes and count the outcomes.
