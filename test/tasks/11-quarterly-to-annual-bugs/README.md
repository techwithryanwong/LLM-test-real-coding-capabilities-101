# Task 11 — Wrong Annual Numbers From Quarterly Data (Python)

## Scenario

Charts can switch from quarterly to annual. The vendor only sends **quarterly** statements, so annual
figures are built from quarters in `statements/annual.py`, and window settings such as "lag 4 quarters"
are rescaled to the new frequency with `scale_count`.

Analysts report that annual charts are wrong: a half-reported current year shows as a crash in
revenue, companies whose fiscal year ends in June get mixed-up years, cash balances look four times too
big, and some "year over year" growth numbers compare years that are two years apart. Rescaled windows
are also wrong. There is **more than one bug**.

## Facts about the data (`statements/source.py`, `data/statements.json`)

- Rows: `symbol, fiscal_year, fiscal_period (Q1..Q4), date (quarter end), filed, revenue, cash`.
- A fiscal year need not match the calendar year (`ZETA`'s FY2023 runs Jul 2022 – Jun 2023).
- A restated quarter appears twice; the row with the later `filed` date replaces the earlier one.
- A value can be `null` (not reported); a quarter can be missing entirely.

## Required behaviour

- `annual_from_quarters(rows, item, kind)`:
  - groups by `fiscal_year`; a year is included only if all four quarters Q1–Q4 exist and have a
    non-null `item` value (after restatements);
  - `kind="flow"`: value = sum of Q1–Q4; `kind="balance"`: value = Q4's value;
  - `date` = the Q4 date; rows sorted by `fiscal_year`.
- `yoy_growth(annual)`: growth only against the **immediately previous** fiscal year (skip a year when
  the previous one is missing or zero); `growth_pct` rounded to 2 decimals.
- `scale_count(n, old, new)`: the same length of time in periods of `new`
  (`PER_YEAR`: daily 252, weekly 52, monthly 12, quarterly 4, annual 1). `n == 1` stays 1. If the
  result is not a whole number, raise `NotWhole` (do not round). Result must be ≥ 1.

## Rules

- Do not edit `data/`, `source.py` or the tests. Standard library only, Python 3.9+.
- Keep the function names and signatures.

## Run the tests

```sh
cd python && python3 -m unittest discover -s tests -t .
```

## Deliverable

The fixed source. In your final response, list every bug you found and how each one showed up in a chart.
