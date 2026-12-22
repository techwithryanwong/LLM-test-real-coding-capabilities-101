# Task 09 — Review round carryover

**Root cause:** `create_round` always inserted fresh items; nothing moved a chart out of an older open round, so the client saw the same chart on two links and could answer twice — the old answer was silently lost.

**Fix (in `reviews/rounds.py:create_round`):**
- Dedupe codes (sent once at first position).
- Validate every code against `charts` first — an unknown code raises `UnknownChart` and writes **nothing** (all-or-nothing; the transaction is opened only after validation).
- Inside one `BEGIN IMMEDIATE ... COMMIT` transaction:
  - Create the round and its items; set charts to `in_review`; add the usual `Sent for review in round N (vX)` note.
  - For each chart, find every item in older **open** rounds. Delete those old items (the chart now appears only in the new round). Items in `submitted`/`closed` rounds are never touched.
  - **Same version:** copy `verdict`, `comment`, `answered_by` into the new item (the client can still change it).
  - **Newer version** with a verdict or comment: do not copy. Instead add to the chart's thread: a `client_comment` note (comment text, version = old version, author = old answered_by) and a `status` note with the text `"<Label> in round <old number> (v<old version>) before v<new version> was sent"`, Label = `Approved` / `Changes requested` / `Comment`.
  - An older open round left with no items becomes `closed` with `closed_at` set (current UTC text).
- Return `{"number", "items", "moved_from"}` where `moved_from` has one entry per older round that gave up charts: `{"round", "charts", "closed"}`, sorted by round number. `moved_from` is empty when nothing moved.
- Any failure rolls the whole transaction back and re-raises, so partial writes never persist.

**Verification:** `python3 -m unittest discover -s tests -t .` passes (4/4), plus edge-case checks: unknown code writes nothing, duplicate codes sent once at first position, closed rounds are never modified, newer-version charts carry thread notes and are not copied.
