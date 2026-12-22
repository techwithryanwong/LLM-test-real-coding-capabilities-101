# Reference answer — Task 09: Review Links That Take Over Charts

> For evaluators: this is what a complete, correct final response looks like. Compare the candidate's
> write-up (`test/answers/task-09-*.md`) and code against it, then score with `rubric.md`.

**Root cause:** `create_round` only inserted new items. A chart still waiting in an older open round
stayed there too, so it was on two links and the client's earlier answer was lost.

**What changed (only `reviews/rounds.py`):**
1. Remove duplicate codes (first position wins) and check every code against `charts` **before writing
   anything**; an unknown code raises `UnknownChart` with nothing written.
2. In one transaction: create the round and its items as before (numbering, positions, status
   `in_review`, the "Sent for review in round N (vX)" note).
3. For each chart, find its items in **other open** rounds only (`submitted` / `closed` rounds are
   history and are never touched) and delete them, so the chart is on the new link only.
4. **Same version:** copy `verdict`, `comment`, `answered_by` into the new item.
5. **Newer version** and the old item had a verdict or comment: don't copy (the answer was about the old
   chart). Add to the chart's thread a `client_comment` note with the comment (old version, author = old
   `answered_by`) if there was one, and a `status` note
   `"<Label> in round <old number> (v<old version>) before v<new version> was sent"` with Label
   `Approved`, `Changes requested`, or `Comment` (comment, no verdict).
6. An older open round left with no items becomes `closed` with `closed_at` set; a round that still has
   other charts stays `open`.
7. Return the existing keys plus `moved_from`: `{"round", "charts", "closed"}` per older round that gave
   up charts, sorted by round number, `[]` when nothing moved.

**How it is atomic:** validation runs first, then all writes run between `BEGIN` and `COMMIT`; any
exception runs `ROLLBACK` and re-raises, so a failure leaves no round, items, notes or moves behind.

**Verification:** visible tests 4/4 pass; also checked unknown code writes nothing, duplicates sent once,
submitted rounds unchanged, partial moves keep the old round open, several rounds sorted in `moved_from`.
