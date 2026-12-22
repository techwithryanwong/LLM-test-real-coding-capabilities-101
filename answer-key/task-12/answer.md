# Reference answer — Task 12: Long Price Histories Cut Off Without an Error

> For evaluators: this is what a complete, correct final response looks like. Compare the candidate's
> write-up (`test/answers/task-12-*.md`) and code against it, then score with `rubric.md`.

**Why the bug was silent:** the loader made one `history` call for 1990–2025. The vendor returns at most
`max_rows` (5,000) rows, **newest first**, with HTTP 200 and no flag when it cuts a response off. So the
call returned the latest 5,000 trading days (from 2006-11-02), the loader reversed them and the chart
drew a valid-looking series that simply started in 2006. OLDCO has 9,392 rows in the range.

**What changed (`prices/loader.py`):**
- `start > end` raises `ValueError`.
- Walk the range in non-overlapping windows of at most 15 calendar years (next window starts the day
  after the previous end; 29 Feb handled).
- A window that returns `>= api.max_rows` rows is treated as cut off: its rows are thrown away, it is
  recorded in `capped` as `{"start", "end"}`, and it is fetched again as two halves, recursively.
- Rows are keyed by date (no duplicates at edges) and returned oldest first.
- `calls` = `api.calls` after minus before, so it counts only this load.

**How it notices a smaller limit than documented:** it never trusts the documented 5,000; it compares
each response with `api.max_rows` and splits any window that comes back full, so a 300-row limit is found
and handled by splitting. "Exactly at the limit" counts as cut off, because a full response can't be told
apart from a cut one.

**Results:** OLDCO 1990–2025 with the default limit: 3 calls, nothing capped, all 9,392 rows. With
`max_rows=300` every row is still returned, windows are listed in `capped`, and calls stay close to the
minimum. Visible tests 2/2 pass.
