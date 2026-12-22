# Task 10 — Rewrite Saved Chart Code for New Tickers (Python, `ast`)

## Scenario

A chart service stores the Python code that drew each chart. When a user only changes the tickers,
we want to **redraw by rewriting that saved code** instead of asking an AI to write new code (seconds
instead of a minute, and no cost). If the code can't be rewritten *safely*, `patch` must raise
`NotPatchable` so the caller falls back to regenerating the chart. **A wrong chart is much worse than
a refusal.**

The current `redraw/patch.py` does a plain text replace. It corrupts unrelated text, ignores added
tickers, and silently changes logic it doesn't understand. Replace it with a real implementation.

## Contract: `patch(code: str, old: list[str], new: list[str]) -> str`

`old` are the chart's current tickers (in order), `new` the requested ones (any length ≥ 1). A
**ticker occurrence** is a string constant, or a whole word inside a string, equal to one of `old`.
"Whole word" means not touching `[A-Za-z0-9_]` on either side (`"AAAX"`, `"AAA_close"`, `"aaa"` are
not occurrences of `AAA`).

1. **Ticker collections.** A list, tuple or set literal whose elements are all string constants and
   whose set of elements equals `set(old)` (any order) becomes `new`, same container type, in the
   order of `new`.
2. **Ticker-keyed dicts.** A dict literal whose keys are all string constants and whose key set equals
   `set(old)`: if `len(new) == len(old)`, rename keys positionally (`old[i]` → `new[i]`) and keep the
   values; otherwise raise `NotPatchable`.
3. **Text.** Any other string constant (including the literal parts of f-strings) that contains
   ticker occurrences:
   - if it contains **all** of `old`, in `old` order, joined by one separator (any of `", "`, `" vs "`,
     `" / "`, `" and "`), that run is replaced by `new` joined by the same separator;
   - otherwise, if `len(new) == len(old)`, each occurrence is replaced by the ticker at the same
     position in `new`;
   - otherwise raise `NotPatchable`.
4. **Anything else is logic.** A string constant that *is* a ticker and is not inside a collection
   from rules 1–2 (comparisons, `prices["AAA"]`, `bench = "AAA"`, a function argument, a smaller or
   larger list) means the code depends on that ticker: raise `NotPatchable` (message names the ticker).
5. If `new == old`, return `code` unchanged. The result must be valid Python; formatting and comments
   may change. Nothing other than the occurrences above may change.

## Rules

- Standard library only (`ast` is the intended tool), Python 3.9+. Do not edit the tests.
- Keep `patch` and `NotPatchable` in `redraw/patch.py`.

## Run the tests

```sh
cd python && python3 -m unittest discover -s tests -t .
```

## Deliverable

`redraw/patch.py`. In your final response, list the cases you refuse and why.
