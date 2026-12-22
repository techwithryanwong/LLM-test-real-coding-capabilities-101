# Answer key — Task 11: Wrong Annual Numbers From Quarterly Data

Based on real work: switching charts from quarterly to annual when the data vendor only sends quarterly
statements (flows summed over four complete quarters, balances taken at Q4), and rescaling count
settings (lags, windows) without silently rounding.

## The planted bugs (starter `statements/annual.py`)

1. Groups by the **calendar year of `date`**, not `fiscal_year` (ZETA's June year-end mixed up).
2. Includes **incomplete years** (half-reported 2025, missing quarters) and skips nulls instead of dropping the year.
3. Ignores **`kind`**: balances are summed (cash ×4).
4. Ignores **restatements**: both rows of a restated quarter are summed.
5. `yoy_growth` compares **adjacent rows**, not adjacent years (FY2023 compared with FY2021 when FY2022 is missing).
6. `scale_count` is **inverted** and **rounds silently**; `1` handling missing.

## Reference

`solution/python/statements/annual.py` — latest-filed row per (fiscal_year, quarter), complete non-null
years only, flow = sum / balance = Q4, Q4 date; growth against `year - 1` only; exact `Fraction` scaling
with `NotWhole`.

## Hidden grader

Copy `grader/python/tests/test_hidden_grader.py` into `python/tests/`; run
`python3 -m unittest discover -s tests -t .`.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Fiscal-year grouping and complete-year rule (per item nulls). |
| 1 | Flow vs balance and restatements correct. |
| 1 | Growth only against the immediately previous year. |
| 1 | `scale_count` exact, inverted direction fixed, `NotWhole` instead of rounding, 1 stays 1. |

Deduct for each bug found but not reported in the final response. Award 0 for edited data/tests or
hard-coded symbols/years.
