# Answer key — Task 10: Rewrite Saved Chart Code for New Tickers

Based on a real feature: chart controls redraw charts by rewriting the saved chart code with an AST
instead of asking an LLM for new code, and refuse (fall back) whenever the rewrite could be wrong.

## Reference

`solution/python/redraw/patch.py`: an `ast.NodeTransformer` that replaces ticker collections (list /
tuple / set with exactly the old ticker set), renames ticker-keyed dict keys positionally (refuses on a
size change), rewrites text (runs of all old tickers joined by a separator first, then positional
replacement on the remaining pieces, refused on a size change), treats f-string literal parts as text,
and raises `NotPatchable` for any other string constant that is a ticker. Uses regex word boundaries
`(?<![A-Za-z0-9_])…(?![A-Za-z0-9_])` and simultaneous substitution (swaps don't collide).

## Hidden grader

Copy `grader/python/tests/test_hidden_grader.py` into `python/tests/`; run
`python3 -m unittest discover -s tests -t .`. 15 checks: container types and order, dict values kept,
dict size refusal, lookup/partial-list refusal (message names the ticker), f-string runs and literal
parts, positional text, scattered-text refusal, swap without collision, add-with-overlap without double
rewrite, all separators, word boundaries, identity returns the same object, valid output.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | AST-based collections and dicts per contract (types, order, positional keys, size refusal). |
| 1 | Text rules: runs with separators, positional fallback, word boundaries, f-strings. |
| 1 | Refuses every logic use; never returns a silently wrong chart. |
| 1 | Handles collisions (swap / overlap) and the identity case; valid Python out. |

Award 0 for string-replace approaches that pass visible tests only, or for edited tests. A solution that
refuses everything (raises always) fails the visible tests and scores 0.

## Verified results

Starter: visible 3 of 4 fail (only the plain same-count swap passes). Reference: visible 4/4, hidden 15/15.

## Common failure patterns

- Regex/text replacement instead of `ast`: breaks `AAA_close`, swaps in sequence, misses f-string parts.
- Rewriting logic uses (`prices["AAA"]`, a benchmark variable) instead of refusing.
- Resizing a ticker-keyed dict by inventing values.
- Double rewrite on overlapping adds (`AAA vs BBB vs CCC vs CCC`).
- Returning a reformatted copy when `new == old` (must be the same string).

## Reference answer

`answer.md` in this folder is a complete, correct final response, for comparing the candidate's write-up.
