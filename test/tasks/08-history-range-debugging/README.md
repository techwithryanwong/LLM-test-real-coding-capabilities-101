# Task 08 — Empty Chart From a Date-Range Bug (Python)

## Scenario

The "active share over time" chart compares how far a fund's holdings are from the index at each
reporting date. Users report that the chart is **empty for every fund**: instead of a line they only
see the note *"GRWX: not enough history in the selected period"*, even for funds that have filed
holdings every quarter for years. No error is raised anywhere.

The request path is:

```
app.active_share_chart  ──►  loader.load_holdings  ──►  source.FilingSource (data vendor)
          │
          ├──►  metrics.active_share
          └──►  chart.build_series
```

Facts about the vendor data (`python/data/filings.json`, read through `FilingSource`):

- `filings(fund)` returns every filing the fund ever made, in **no particular order**.
- A fund files once per reporting `period` (quarter-end date). Sometimes it files an **amendment**
  for a period it already reported: same `period`, later `accepted` timestamp. The amendment
  replaces the earlier filing for that period.
- Each call to the vendor costs money; `FilingSource.calls` counts them.

## Your job

1. Reproduce the empty chart with the tests.
2. Find the layer that loses the history and fix the root cause there.
3. Keep the chart rule that a line needs at least two points. Lowering it, padding points, or
   special-casing funds hides the bug instead of fixing it.

## Rules

- Do not edit `data/`, `source.py` or the tests.
- Standard library only, Python 3.9+.
- Keep the public functions and their signatures.

## Run the tests

```sh
cd python && python3 -m unittest discover -s tests -t .
```

The starter fails. A correct fix makes all tests pass.

## Acceptance criteria

- Each fund gets one point per reporting period between `start` and `end` (inclusive), in date order.
- When a period has an amendment, the latest accepted filing for that period is used.
- Periods outside the range are not shown; a fund with fewer than two periods in range gets the note,
  not an exception.
- The vendor is called at most once per fund per chart.

## Deliverable

The changed source files. In your final response, say which layer lost the history, why nothing
failed loudly, and what you changed.
