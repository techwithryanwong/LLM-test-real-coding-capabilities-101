# Task 11 — Quarterly-to-annual bugs

**Bugs found (and how each showed up):**

1. **Grouped by calendar year from `date` instead of `fiscal_year`** (`by[int(r["date"][:4])]`). A fiscal year need not match the calendar year (ZETA's FY2023 runs Jul 2022 – Jun 2023), so ZETA's fiscal years were split across two calendar years. Fix: group by `int(r["fiscal_year"])`.
2. **Summed every quarter row instead of restating** (no restatement handling; later-filed quarter rows were both summed into the year). Fix: dedup per `(fiscal_year, fiscal_period)` keeping the row with the later `filed` date.
3. **Never checked that all four quarters exist and are non-null** — a half-reported year was charted as a full year with an understated value, showing up as a crash in revenue. Fix: require Q1–Q4 present with non-null `item` values (after restatements), else the year is excluded.
4. **`kind="balance"` summed quarters instead of taking Q4** — cash balances looked four times too big. Fix: balance = Q4's value.
5. **`yoy_growth` zipped adjacent elements and skipped zero values but never the immediately-previous-fiscal-year check** — growth between a missing year (e.g. 2021 → 2023, skipping 2022) compared years two apart. Fix: compute only when `cur_year == prev_year + 1` and `prev.value != 0`.
6. **`scale_count` used `n * PER_YEAR[old] / PER_YEAR[new]`** — e.g. 4 quarters became 16 annual periods instead of 1 (and 12 months became 3 quarters instead of 4). Fix: same length of time: `n * PER_YEAR[new] / PER_YEAR[old]`; `n == 1` stays 1; if the result is not a whole number or < 1, raise `NotWhole` instead of rounding.

**Verification:** `python3 -m unittest discover -s tests -t .` passes (2/2): ACME revenue growth correct (13.04 / 7.69 / 14.29), quarterly→annual window is 1, monthly→quarterly is 4.
