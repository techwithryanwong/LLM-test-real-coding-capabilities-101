# Task 09 — Review Links That Take Over Charts (Python + SQLite)

## Scenario

Charts are sent to a client for review in **rounds**. Each round is one link; the client opens it,
answers each chart (approve, or ask for changes with a comment) and finally submits. A round is
`open` until it is submitted (`submitted`) or closed by us (`closed`).

Today `create_round` always adds fresh items. When a chart that is still waiting in an older **open**
round is sent again, it shows up on two links, and the client's earlier answer is lost. Make a new
round **take charts over** from older open rounds.

The schema and helpers are in `reviews/db.py`; the feature belongs in `reviews/rounds.py`.

## Required behaviour of `create_round(conn, codes, by="admin")`

1. **Move, don't copy.** For every chart in `codes` that has an item in another round whose status is
   `open`, the old item is deleted; the chart appears only in the new round. Items in `submitted` or
   `closed` rounds are history and are never changed.
2. **Keep the client's answer.**
   - The old item was for the **same version** as the new item: copy `verdict`, `comment` and
     `answered_by` into the new item (the client can still change it).
   - The new item is a **newer version** and the old item had a verdict or a comment: do not copy it.
     Instead add to the chart's thread:
     - if there was a comment, a `client_comment` note with that comment (`version` = old version,
       `author` = old `answered_by`);
     - a `status` note with the text
       `"<Label> in round <old number> (v<old version>) before v<new version> was sent"`,
       where `<Label>` is `Approved`, `Changes requested`, or `Comment` (comment without a verdict).
3. **Close emptied rounds.** An older open round left with no items is set to `closed`, with
   `closed_at` set (any non-empty timestamp text).
4. **Report it.** The return value also has `"moved_from"`: one entry per older round that gave up
   charts, `{"round": <number>, "charts": <count moved>, "closed": <bool>}`, sorted by round number
   (empty list when nothing moved).
5. **All or nothing.** If any code is unknown, raise `UnknownChart` and write **nothing** (no round,
   no items, no notes, no moves). Codes repeated in the list are sent once, at their first position.

Everything else that `create_round` does today (round numbering, positions, status `in_review`,
the "Sent for review in round N (vX)" note) stays as it is.

## Rules

- Do not edit `reviews/db.py` or the tests. Standard library only, Python 3.9+.
- Keep `create_round`'s signature and the existing return keys.

## Run the tests

```sh
cd python && python3 -m unittest discover -s tests -t .
```

## Deliverable

The changed source. In your final response, explain how you made the operation atomic and how you
handled the newer-version case.
