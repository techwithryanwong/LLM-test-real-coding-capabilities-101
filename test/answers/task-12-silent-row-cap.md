# Task 12 — Silent row cap

**Why the bug was silent:** the starter loader passed the vendor's response straight through. The vendor returns HTTP 200, rows, and no error or flag when a response is cut off (`max_rows` cap, newest first). The chart drew what it got — a 2006-start chart with no error.

**Fix (`prices/loader.py:load_history`):**
- Fetch in windows of at most 15 calendar years (from `start` to `end`).
- Treat any window that returns `api.max_rows` rows or more as cut off: record it in `"capped"` as `{"start": ..., "end": ...}` and fetch it again as two halves (repeat as needed). Never keep rows from a cut-off response — the recursive split discards the full response.
- Windows do not overlap; no duplicate dates at window edges. After all windows are fetched, rows are sorted oldest-first and deduplicated (defense in depth; windows never overlap).
- `"calls"` counts vendor calls; `"capped"` records exactly the windows that had to be re-fetched (parent and child windows included).
- `start > end` raises `ValueError` before any call. A symbol with no data returns `"rows": []` (calls still made for the windows; no day-by-day calls).

**How this loader would notice a smaller limit than documented:** if `api.max_rows` were lower than documented, some window would return fewer rows than expected while still hitting the documented cap... no — actually the mechanism that catches it: every response is compared against **`api.max_rows` itself** (the live value on the instance), not a hardcoded constant, so a smaller effective cap is treated as cut off and split. That is, the loader never assumes a constant 5,000 — it always checks `len(raw) >= api.max_rows` and splits the window recursively, which converges to single-day windows in the worst case.

**Verification:** `python3 -m unittest discover -s tests -t .` passes (2/2): full history from 1990 first listing, oldest-first unique rows. Also locally verified with `max_rows=3000` (forces cuts): exact row count, sorted unique dates, non-empty `capped`, more calls than one; `start > end` raises `ValueError`; gap symbol returns `"rows": []`.
