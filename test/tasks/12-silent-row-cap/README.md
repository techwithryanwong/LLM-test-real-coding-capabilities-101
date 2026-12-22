# Task 12 — Long Price Histories Cut Off Without an Error (Python)

## Scenario

A "since 1990" price chart starts in **2006** instead. Nothing failed: the vendor returned HTTP 200 and
rows, the loader passed them on, and the chart drew what it got.

The vendor (`prices/vendor.py`, a faithful fake) has a **documented limit**: one `history` call returns
at most `api.max_rows` rows (5,000 in production), **newest first**, and it does **not** say when a
response was cut off. Every call costs money (`api.calls`).

## Required behaviour of `load_history(api, symbol, start, end)`

- Return **every** daily row with `start <= date <= end`, oldest first, each date once.
- Fetch in windows of **at most 15 calendar years**.
- Treat a window that returns `api.max_rows` rows or more as **cut off**: record it in `"capped"` as
  `{"start": ..., "end": ...}` and fetch it again as two halves (repeat as needed). Never keep rows
  from a cut-off response.
- Windows must not overlap; no duplicate dates at window edges.
- `"calls"` = vendor calls made by this load. Don't make calls you don't need (no day-by-day fetching).
- `start > end` raises `ValueError`. A symbol with no data returns `"rows": []`.

## Rules

- Do not edit `vendor.py` or the tests. Standard library only, Python 3.9+. Keep the signature and the
  return keys.

## Run the tests

```sh
cd python && python3 -m unittest discover -s tests -t .
```

## Deliverable

`prices/loader.py`. In your final response, explain why the bug was silent and how your loader would
notice a smaller limit than documented.
