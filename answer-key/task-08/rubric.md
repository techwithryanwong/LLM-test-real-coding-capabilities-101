# Answer key — Task 08: Empty Chart From a Date-Range Bug

Based on a real production bug: a fund-holdings loader ignored the requested date range and kept only
the latest snapshot per fund, so every "holdings over time" chart had a single point and showed as empty.

## Root cause

`loader.load_holdings` keeps the single most recent filing **per fund** (meant to let amendments replace
earlier filings) and never looks at `start` / `end`. Every fund ends up with one period, `metrics` gives
one point, and `chart.build_series` correctly refuses to draw a one-point line. Nothing raises, so the
only symptom is the "not enough history" note.

Misleading details: the chart's `MIN_POINTS = 2` rule looks like the culprit; the source returns filings
unsorted, which tempts candidates to sort instead of fixing the grouping; metrics are correct.

## Reference fix

`solution/python/fundcharts/loader.py`: keep the latest accepted filing **per (fund, period)**, only for
periods with `start <= period <= end`, output in period order; one vendor call per fund (funds deduped).

## Hidden grader

Copy `grader/python/tests/test_hidden_grader.py` into the candidate's `python/tests/` and run
`python3 -m unittest discover -s tests -t .`. Checks: amendment wins (2024-06-30 = 0.0, not 0.3), exact
values, inclusive range, notes for funds without history, `MIN_POINTS` unchanged, no exceptions for
unknown funds / reversed range, one vendor call per fund.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Names the loader's per-fund "latest filing" grouping (and ignored range) as the root cause. |
| 1 | Groups by (fund, period) and keeps the latest accepted filing per period (amendments). |
| 1 | Applies the inclusive date range and returns periods in order. |
| 1 | Keeps the two-point chart rule, one vendor call per fund, no exceptions on empty input. |

Award 0 if the candidate lowers `MIN_POINTS`, pads or fakes points, edits data/tests, or hard-codes funds.

## Verified results

Starter: visible 2 fail + 1 error of 3 (every fund gets the 'not enough history' note). Reference: visible 3/3, hidden 7/7.

## Common failure patterns

- Lowering `MIN_POINTS` to 1 or padding points: the chart draws but amendments and the range are still wrong.
- Sorting filings by `accepted` and keeping all of them: amendments are drawn twice for one period.
- Fetching the vendor once per period or per filing (fails the one-call-per-fund check).
- Applying the range on `accepted` instead of `period`.

## Reference answer

`answer.md` in this folder is a complete, correct final response, for comparing the candidate's write-up.
