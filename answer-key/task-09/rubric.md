# Answer key — Task 09: Review Links That Take Over Charts

Based on a real feature: new client review links take charts over from older open links, keep the
client's answers (copied on the same version, moved into the feedback thread on a newer one), and close
links that end up empty — all in one transaction.

## Reference

`solution/python/reviews/rounds.py`: validates every code first, then inside `BEGIN … COMMIT` (with
`ROLLBACK` on any error) creates the round, moves each chart's items out of other **open** rounds
(copy answer on same version; `client_comment` + labelled `status` note on a newer version), deletes the
old items, closes emptied rounds with `closed_at`, and returns `moved_from` sorted by round number.
Duplicate codes are removed keeping first position.

## Hidden grader

Copy `grader/python/tests/test_hidden_grader.py` into `python/tests/`, run
`python3 -m unittest discover -s tests -t .`. Checks: newer-version notes (text, version, author),
labels (Approved / Changes requested / Comment, nothing for unanswered), partial moves keep the round
open, `closed_at`, submitted rounds untouched, moves from several rounds, atomicity on unknown code
(no round number consumed), duplicates, `answered_by` copied.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Moves items only out of `open` rounds; submitted/closed history untouched. |
| 1 | Same-version answers copied; newer-version answers become the exact thread notes. |
| 1 | Emptied rounds closed with `closed_at`; `moved_from` correct and sorted. |
| 1 | Truly atomic (no partial writes or consumed round number on error); duplicates handled. |

Award 0 if tests or `db.py` are edited, or if the old item is left in place (chart shown on two links).
Common partial-credit failures: validating codes mid-loop without a transaction (round 2 already
inserted), copying answers across versions, closing rounds that still have charts.
