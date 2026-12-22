# Task 10 — Saved-code ticker rewrite

**Root cause:** `patch.py` did a plain text `str.replace` of each ticker — corrupting unrelated text (`AAAX`, `aaa`, `AAA_close`, substrings inside words like `"EXCHANGE"`), ignoring added tickers, and silently rewriting logic it shouldn't have touched.

**Fix:** a real `ast`-based rewriter:
1. Parse the saved code into an AST; build a parent map.
2. **Ticker collections** (list/tuple/set whose elements are all string constants and whose element set equals `set(old)`) become `new`, same container type, in `new` order. A set of string constants is the collection (lists keep order; 1-tuples keep their trailing comma).
3. **Ticker-keyed dicts** (dict whose key set equals `set(old)`): if `len(new) == len(old)`, rename keys positionally (`old[i]` → `new[i]`) keeping values; otherwise raise `NotPatchable`.
4. **Any other string constant** (including literal parts of f-strings) that contains ticker occurrences:
   - All of `old` present in `old` order, joined by a single separator (`", "`, `" vs "`, `" / "`, `" and "`): replace the whole run with `new` joined by the same separator (f-string fragments stay unquoted).
   - Otherwise, if `len(new) == len(old)`: replace each whole-word occurrence positionally; otherwise raise `NotPatchable`.
5. **Whole-ticker strings in logic** (comparisons, `prices["AAA"]`, `bench = "AAA"`, function arguments, smaller or larger lists): raise `NotPatchable` naming the ticker.
6. `new == old` → return the code unchanged.
7. Occurrences are whole-word only: `[A-Za-z0-9_]` on either side of a match disqualifies it.
8. Edits are applied back-to-front by AST positions so earlier edits don't shift later spans. The result is re-parsed implicitly via `ast.parse` and the replacements build valid Python.

**Refusals (and why):** any logic usage of a ticker (comparisons, dict keys/values that are ticker strings, function arguments, non-collection strings that aren't a single ticker), ticker-keyed dicts with a changed ticker count, text with tickers whose count changed and no run pattern matched, and non-string collections. Wrong charts are worse than refusals — the caller falls back to regeneration.

**Verification:** `python3 -m unittest discover -s tests -t .` passes (4/4), plus edge-case checks: same-count dict renames positionally, f-string literal parts rewritten without re-quoting, larger collections refused, unchanged lists returned byte-identical.
