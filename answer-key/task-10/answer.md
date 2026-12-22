# Reference answer — Task 10: Rewrite Saved Chart Code for New Tickers

> For evaluators: this is what a complete, correct final response looks like. Compare the candidate's
> write-up (`test/answers/task-10-*.md`) and code against it, then score with `rubric.md`.

**Why the starter was wrong:** a plain `str.replace` per ticker changes text that only contains the
ticker (`"AAA_close"`, `"AAAX"`), rewrites in sequence (swapping AAA and BBB turns everything into one
ticker), ignores added tickers, and silently changes logic such as `prices["AAA"]`.

**Approach:** parse with `ast`, rewrite with an `ast.NodeTransformer`, output with `ast.unparse` (all
replacements happen in one pass, so swaps are simultaneous). If `new == old`, return the input string.

**What is rewritten:**
- List / tuple / set literals of string constants whose set equals `set(old)` become `new` (same type,
  order of `new`).
- Dict literals keyed exactly by `set(old)`: keys renamed positionally, values kept (colours stay).
- Other strings, including literal parts of f-strings, with ticker occurrences on whole-word boundaries
  (`[A-Za-z0-9_]` not touching either side): a run of all old tickers in order joined by `", "`,
  `" vs "`, `" / "` or `" and "` becomes `new` joined the same way; otherwise, same count, each
  occurrence is replaced positionally.

**What is refused (`NotPatchable`, message names the ticker) and why** — a wrong chart is worse than a
refusal:
- A ticker string used as logic: `prices["AAA"]`, `bench = "AAA"`, comparisons, function arguments,
  a list holding only some of the tickers (or extra ones). The code depends on that ticker; renaming it
  would change what the chart computes.
- A ticker-keyed dict when the number of tickers changes: there are no values for the new keys.
- Text naming only some of the tickers when the count changes: no safe positional mapping.
- Empty `old` / `new`.

**Verification:** visible tests 4/4 pass; output always re-parses; swap order, overlapping adds
("AAA vs BBB" → "AAA vs BBB vs CCC" without double rewrite) and word boundaries checked.
