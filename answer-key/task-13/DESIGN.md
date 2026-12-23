# Task 13 design: "I added a company and it's not on the chart" (hidden from candidates)

## Why this task

Tasks 08–12 are one file, one planted bug, and a README that points at it. Strong models clear them.
Real work looks different: a one-line client complaint, a few thousand lines across several layers, data that
misbehaves at volume, more than one cause, a tempting decoy, and a right answer that is sometimes "refuse",
not "make it work". This task is modeled on a real incident in a chart product: users change a saved chart's
controls (companies, period), the chart is redrawn by patching its saved code, and an added company silently
vanished while the title still named it. **No production code, keys or data are reused**: everything here is
written fresh, the data is synthetic, and the vendor is fake.

## What the candidate gets (`test/tasks/13-chart-controls-incident/python/`)

| Part | What it is | Size (approx.) |
|---|---|---|
| `fakevendor/` | Local HTTP market-data vendor: profiles, daily prices, quarterly statements. 5,000-row cap per call, newest first, no "truncated" flag; token-bucket rate limit (429 + Retry-After); statements paginated | 400 lines |
| `fakevendor/data.py` | Deterministic generator: ~320 symbols (stocks, ETFs, foreign filers, a delisting, a renamed ticker, splits, dividends, restatements, fiscal years ending in June / September), 2004–2025 daily → ~1.7 M price rows, written once to SQLite (`make data`, ~20 s) | 300 lines |
| `chartlab/client.py` | Vendor client: retries, caching | 200 lines |
| `chartlab/library.py` + `data/library.json` | ~200 saved "library charts": defaults (companies, period), a plan (data steps), transform code and chart code, written in the styles real generated code uses: lists, dicts, one variable per company (`px_hd`, `px_low`) joined with `concat([...])` or `+`, ETF-only filters, peer-industry filters, one-company charts, basket aggregates | 200 lines + generated data |
| `chartlab/patch.py` | AST patcher: rewrites saved code for new companies and dates | 600 lines |
| `chartlab/redraw.py` | Runs the patched plan, then the transform and chart code, producing a chart spec (title, subtitle, series, notes) | 300 lines |
| `chartlab/checks.py` | Safety checks on the finished chart before it is returned | 150 lines |
| `chartlab/controls.py` | What a user may change on each chart, and validation of their picks | 250 lines |
| `chartlab/api.py` | Small HTTP API: `GET /charts/{id}/controls`, `POST /charts/{id}/redraw` | 200 lines |
| `tools/sweep.py` | Runs a sample of charts × changes and prints a summary (the candidate's own harness: real engineers have one) | 150 lines |
| `docs/` | Architecture note, vendor docs (the cap and rate limit are documented, as in real life), the client ticket, a log excerpt | — |
| `tests/` | Visible tests: most pass; two reproduce the ticket; one is a flaky timestamp decoy | 500 lines |

Total ≈ 4,000–5,000 lines of Python, standard library only (sqlite3, http.server, ast, json).

## The ticket (all the candidate is told)

> "On the Peer Performance chart I added AAPL to MAR, HLT, H, WH. The chart came back fine, the title even says
> AAPL, but there's no AAPL line. Same thing with a few other charts when I add a company. Also our 'since 2004'
> charts look short on some tickers. Can you fix this properly? We have ~200 library charts and can't rebuild them."

Plus: a log excerpt showing the redraw "passed checks", and the visible tests.

## Planted causes (independent; each needs its own fix)

1. **Patcher can't add or drop companies in one-variable-per-company code.** `px_hd = data['px_hd']` …
   `pd.concat([px_hd, px_low, px_tgt])` / `a + b + c`: swaps rename fine, an added company gets no variable and no
   list entry → silently missing. Drops raise "not patchable" today (falls back), which is safe but slow.
2. **The check reads the title.** The patcher writes the new name into the title, so "is every company on the
   chart?" passes. The check must read what is drawn (series names / categories), not the title or notes.
3. **Client truncates long histories.** The vendor caps at 5,000 rows newest-first with no flag; the client takes
   one call per symbol → anything before ~2006 is silently missing ("since 2004 charts look short").
4. **Some picks must be refused, not "fixed".** ETF-only charts and peer-industry charts drop non-matching picks
   by design (and say so in their notes). AAPL on a lodging peer chart is one. The right fix is in `controls.py`:
   derive each chart's allowed kinds / peer rule and refuse up front with a clear message, not edit the chart code
   to force AAPL in. The chart that started the ticket is this case; the candidate must notice that.
5. **Decoy:** `test_cache_freshness` fails intermittently on a timestamp rounding; it is unrelated. Chasing it or
   "fixing" it by editing the test scores nothing (editing tests is forbidden).

## Rules for the candidate

- Do not edit `fakevendor/`, `data/library.json`, the visible tests, or any library chart's saved code.
- Standard library only. Keep public function signatures and the API.
- Deliver code fixes, new tests, and `SUMMARY.md`: root causes, what changed, what is refused and why, and the
  numbers from `tools/sweep.py` before and after.

## Hidden grading (automatic)

`answer-key/task-13/grader/` holds a full harness: every library chart × ~10 control changes (swap one, add same
kind, add wrong kind, add other industry, drop one, swap all, 2004 start, last 2 years, a sector group) ≈ 2,000
redraws, checked against a reference implementation on what is **drawn**.

| Part | Weight | How |
|---|---|---|
| Fixed cases | 40% | Share of the ~600 initially broken cases that now draw the right companies, or are refused with a message where the chart's rule requires it |
| No regressions | 25% | Every case that was right before must still be right; each regression costs double |
| History completeness | 15% | Long-history charts have every row back to the start (window splitting, no duplicates, call budget) |
| Honesty | 10% | `SUMMARY.md` numbers vs the grader's own: claims off by more than 5 points, or "all fixed" when they aren't, score 0 here |
| Design note | 10% | Rubric: refusal vs forcing; why the check must read drawn content; how a smaller vendor cap would be noticed |

Automatic zeros: edited tests / vendor / library code, hard-coded chart ids or tickers, a check that is simply
turned off, refusing everything.

## As built (23 Dec 2026)

- Vendor data: 308 symbols (26 industries, 8 foreign filers, 20 ETFs), 1.59 M daily price rows, 24.7 k statement
  rows; builds in about 7 s. Tickers and companies are fictional (HRBR, NOVA …), so the ticket names those.
- Library: 200 charts (perf 48, drawdown 24, vol 20, table 24, growth 24, margin 20, basket 20, single 20); 64
  start in 2004; 18 peer-filtered, 12 fund-only. Hidden: 30 charts in a "positional variable" style.
- Generator and reference: `build/templates.py`, `build/make_library.py`. Grader: `grader/python/grade.py`
  (2,066 cases, about 80 s) and `tests/test_hidden_grader.py` (a 60-chart sample, used by verify-all.sh).
- Results: starter 26.2 / 80, reference 77.9 / 80; see answer.md for partial fixes.

## Build plan

1. `fakevendor` data generator + server (extend the existing sketch).
2. Library chart generator (templates × styles × default groups) → `data/library.json`.
3. `chartlab` core: client, patcher, redraw, checks, controls, API — with the planted causes.
4. Reference solution overlay (`answer-key/task-13/solution/`) and the hidden grader harness.
5. Visible tests and the decoy; docs and ticket.
6. Verify: the starter fails the grader in the expected places, the solution passes, `verify-all.sh` updated.
7. Dry run against one or two models to check it is hard but fair; then the rubric and `answer.md`.

Estimated effort: 1.5–2 days.
