# Reference answer — Task 08: Empty Chart From a Date-Range Bug

> For evaluators: this is what a complete, correct final response looks like. Compare the candidate's
> write-up (`test/answers/task-08-*.md`) and code against it, then score with `rubric.md`.

**Which layer lost the history:** `fundcharts/loader.py` (`load_holdings`). For each fund it kept the
single filing with the latest `accepted` timestamp across **all** periods, so every fund was reduced to
one reporting period. It also never looked at `start` / `end`.

**Why nothing failed loudly:** every layer did its job on what it was given. The vendor returned all
filings, `metrics.active_share` correctly computed one value for the one period, and `chart.build_series`
correctly refused to draw a line with fewer than `MIN_POINTS = 2` points and added the note
"GRWX: not enough history in the selected period". One point per fund is valid data, so no exception.

**Misleading details:** `MIN_POINTS = 2` looks like the culprit but is the right rule; the filings come
back unsorted, which invites sorting instead of fixing the grouping; metrics are correct.

**What changed (only `loader.py`):**
- Group filings by **(fund, period)** and keep the latest `accepted` filing per period, so an amendment
  replaces the earlier filing for that period only (GRWX 2024-06-30 becomes 0.0, not 0.3).
- Keep only periods with `start <= period <= end` (inclusive); output in period order.
- Call the vendor once per fund (duplicate funds removed); unknown funds and a reversed range give no rows
  and no exception.

**Result:** GRWX 2023-01-01..2025-12-31 gives 2023-12-31 0.5, 2024-03-31 0.2, 2024-06-30 0.0,
2024-09-30 0.7, 2024-12-31 0.1, 2025-03-31 0.2. NOFX has no history in range and still gets the note.
`MIN_POINTS` is unchanged. Visible tests 3/3 pass.
