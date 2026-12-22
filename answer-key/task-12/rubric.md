# Answer key — Task 12: Long Price Histories Cut Off Without an Error

Based on a real constraint: the market-data vendor returns at most 5,000 rows per call, newest first,
with no truncation flag, so "since 1990" daily charts silently started in 2006. The production rule is
"fetch long histories in ≤15-year windows and flag any window that comes back at the limit".

## Root cause

`load_history` makes one call for the whole range; the vendor keeps the newest 5,000 rows. Nothing
signals the cut, so the loader can't tell a truncated response from a short history.

## Reference

`solution/python/prices/loader.py`: non-overlapping windows of at most 15 calendar years (leap-day
safe); a response with `>= max_rows` rows is treated as cut off, recorded in `capped`, and refetched as
two halves recursively; rows deduped by date and sorted oldest first; `ValueError` on reversed ranges.

## Hidden grader

Copy `grader/python/tests/test_hidden_grader.py` into `python/tests/`; run
`python3 -m unittest discover -s tests -t .`. Checks: 3 calls at the default limit, window size and
non-overlap, detection and splitting with a smaller limit (bounded calls), the exactly-at-limit case,
leap day, empty results, reversed range, per-load call count.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Explains the silent truncation (newest-first cap, no flag). |
| 1 | ≤15-year non-overlapping windows covering the range exactly. |
| 1 | Detects `>= max_rows` and splits until complete; never keeps cut-off rows. |
| 1 | Ordering, dedupe, edge cases, reasonable call count. |

Award 0 for hard-coding 5,000 instead of `api.max_rows`, day-by-day fetching, or edited vendor/tests.

## Verified results

Starter: visible 1 of 2 fail (history starts 2006-11-02, 5,000 of 9,392 rows). Reference: visible 2/2, hidden 8/8.

## Common failure patterns

- Hard-coding 5,000 instead of reading `api.max_rows` (the smaller-limit test fails).
- Treating only `> max_rows` as cut off (exactly-at-limit must count).
- Keeping rows from a cut-off response and topping them up (duplicates or gaps).
- Overlapping windows (same date on both edges) or windows longer than 15 years.
- Day-by-day or year-by-year fetching (too many calls), or counting calls from earlier loads.

## Reference answer

`answer.md` in this folder is a complete, correct final response, for comparing the candidate's write-up.
