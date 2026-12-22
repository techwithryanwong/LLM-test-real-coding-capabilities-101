# Reference answer — Task 11: Wrong Annual Numbers From Quarterly Data

> For evaluators: this is what a complete, correct final response looks like. Compare the candidate's
> write-up (`test/answers/task-11-*.md`) and code against it, then score with `rubric.md`. The task asks
> for **every** bug and how it showed up; deduct for each one missing.

**Bugs found in `statements/annual.py` and how each showed up:**
1. **Grouped by calendar year of `date`, not `fiscal_year`.** ZETA (June year-end) had quarters of two
   fiscal years merged into one calendar year: mixed-up years.
2. **Incomplete years included, nulls skipped.** ACME's half-reported 2025 showed as a revenue crash;
   ACME 2020 (Q2 revenue null) and ZETA FY2022 (Q3 missing) showed low totals instead of being dropped.
3. **`kind` ignored: balances summed.** Cash at year end showed about four times too big. A balance is
   the Q4 value.
4. **Restatements summed.** A restated quarter has two rows (ZETA FY2023 Q2); both were added. The row
   with the later `filed` date must replace the earlier one.
5. **`yoy_growth` compared adjacent rows, not adjacent years.** With FY2022 missing, FY2023 was compared
   with FY2021: "year over year" over two years. Growth is only against `fiscal_year - 1`, and skipped
   when that year is missing or zero.
6. **`scale_count` inverted and rounded silently**, and 1 was not kept as 1. It must give the same length
   of time in new periods (`n * PER_YEAR[new] / PER_YEAR[old]`), exactly; `1` stays `1`; a non-whole
   result raises `NotWhole` (60 days → weekly, 2 quarters → annual) instead of rounding.

**Fix:** latest-filed row per (fiscal_year, quarter); a year only when Q1–Q4 all exist with a non-null
value for that item (so ACME cash 2020 is kept while ACME revenue 2020 is dropped); flow = sum,
balance = Q4; date = Q4 date; sorted by year; exact `Fraction` arithmetic in `scale_count`.

**Results:** ZETA revenue FY2021 820, FY2023 1055 (260+265+255+275), FY2024 1180; ZETA growth only
FY2024 11.85%; ZETA cash 99 / 115 / 125. Visible tests 2/2 pass.
