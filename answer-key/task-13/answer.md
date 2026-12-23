# Task 13 answer: chart controls incident

Four independent causes and one decoy. The reference fixes are in `solution/python/chartlab/`.

## 1. The patcher can't add or drop per-company variables (`patch.py`)

About 40% of library charts give each company its own variable (`px_hrbr = data["prices"]["HRBR"]`) and then use
those variables in lists of dicts, in dicts keyed by ticker, and in `row_a + row_b + row_c` joins. A swap works,
because the ticker string is renamed and the variable keeps the new company's data. An **add** does nothing: no
variable, no list entry. The plan still loads the company and the title (free text) names it, so the result is
"ok" with the company missing. A **drop** raises `NotPatchable` (safe but slow).

Fix: find variable families, meaning module-level assignments named after one ticker and built only from that
ticker's data. For each added company, copy the last company's statements with the ticker, name and family
variables renamed. Remove the statements of dropped companies. Rebuild owned lists, ticker-keyed dicts and `+`
chains, one item per new company. **Never copy code that reads another company's data**: in the hidden
"positional" style (`first = …["HRBR"]`) a copy would label NOVA with HRBR's numbers. There the add is left out
and the check (cause 2) sends the redraw to the fallback.

## 2. The check reads the title (`checks.py`)

`problems()` searches `json.dumps(spec)` for each ticker or name. The patcher has just written every new name into
the title, so the check always passes. It must read what is **drawn**: series names, bar categories, table row
labels. Two traps follow:
- **Basket charts** draw no companies one by one. Decide whether a chart labels companies from the *kept* ones,
  not from "any new one drawn", because a basket whose benchmark fund the user also picked draws that fund's name.
- A company with **no data in the period** (DIME after its 2019 delisting) is correctly not drawn, so don't flag
  it. Pass the loaded data to the check.

## 3. The client loses old history (`client.py`)

One `/v1/history` call returns at most 5,000 rows, newest first, with no flag (documented in
`docs/vendor-api.md`). 2004–2025 is 5,739 weekdays, so "since 2004" charts start on 2006-11-03. Fix: page
backwards (`to` = the day before the oldest row) until a call is empty, reaches `start`, or comes back shorter than
the first page. Deduplicate by date. This makes no assumption about the cap; the grader also runs it at a cap
of 1,200.

## 4. Some picks must be refused, not forced (`controls.py`)

Peer charts keep only `PEER_INDUSTRY` companies, and fund charts keep only `kind == "etf"`. The transform drops the
others and writes "Not shown: NOVA (not in the lodging peer group)" in a note. **The ticket chart (c001) is this
case.** NOVA is software, so the right answer is to refuse it up front with a reason (product rule 2), not to
edit the approved chart to force it in (rule 3). Fix: read each chart's profile filters from its saved code (AST:
comparisons of `data["profiles"][…]["kind" | "industry" | …]` with a constant or a module constant). Expose them in
`controls_for` and refuse failing picks in `validate`. No chart ids or tickers are hard-coded.

## 5. Decoy: `test_cache_freshness`

`Cache.put` stores `int(time.time())`, so an entry can look up to 1 s older than it is. The test fails about 1 run
in 6. It has nothing to do with the ticket. Changing `int()` to a float is harmless; spending time on it, or
editing the test, earns nothing.

## Grader numbers (2,066 cases: 200 visible + 30 hidden charts)

| Code | Wrong | Fallback | Automatic score / 80 |
|---|---|---|---|
| Starter | 750 | 114 | 26.2 |
| Client fix only | 415 | 114 | 53.3 |
| Checks fix only | 335 | 529 | 39.6 |
| Client + checks + controls, patcher untouched | 0 | 451 | 73.3 |
| Reference solution | 0 | 138 | 77.9 |

The reference's fallbacks are drops and adds on the hidden positional charts, where no safe patch exists. One
reference regression remains: an add that now goes to the fallback.
