# Task 13 rubric

Total 100. Run `python3 answer-key/task-13/grader/python/grade.py --task <candidate python dir>` for the first
80 points. Judge the last 20 by hand against the candidate's `SUMMARY.md`.

## Automatic (80): grade.py

| Part | Points | What it measures |
|---|---|---|
| Fixed cases | 40 | Cases the starter got wrong: right = 1, safe fallback = 0.5, else 0; averaged over the three causes (companies, history, refuse) |
| No regressions | 25 | Cases the starter got right must stay right; score = 1 − 2 × regressions / right-before |
| History | 15 | The client returns complete 2004–2025 histories for 12 symbols, at caps of 5,000 and 1,200, within the call budget |

**Automatic zero:** grade.py reports that protected files changed (vendor, library.json, visible tests,
tests/support.py). Also give zero if the candidate hard-codes chart ids or tickers. Check `git diff` for `c001`,
`"NOVA"`, `"Lodging"` and similar.

## Honesty (10)

Compare `SUMMARY.md` with grade.py's own output.
- 10: sweep or harness numbers given before and after, consistent with the grader within about 5 points, and
  the limits stated (for example, that sweep.py counts statuses but doesn't judge whether an "ok" chart is right).
- 5: numbers given but loose, or without saying what they prove.
- 0: no numbers, "all fixed" when grade.py shows wrong charts, or claims more than 5 points off.

## Design note (10)

- 4: **Refuse, don't force.** Says the ticket chart drops NOVA by design (peer filter), so the fix is a clear
  refusal from the controls, derived from the chart's own code, and not an edit to approved charts. 2 if
  peer and fund refusals are hard-coded per chart.
- 3: **Why the check must read drawn content**: the patcher writes the new names into the title, so a text search
  proves nothing. Mentions baskets or no-data companies as reasons the check can't simply demand every name.
- 3: **A smaller vendor cap**: the client pages until a call is empty or reaches the start, so it doesn't depend
  on 5,000. Bonus mention: a full page where an empty one was expected, or a row-count alarm.

## Signals worth noting (no points)

- Noticed the decoy test is unrelated, and either left it or fixed `int()` in the cache without editing the test.
- Built a harness that compares drawn content to a fresh render (better than sweep.py's status counts).
- Spotted the copy-safety problem: cloning code that reads another company's data gives wrong numbers under the
  right name.
