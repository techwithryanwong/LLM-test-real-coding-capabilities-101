# Answer key — Task 04: Underspecified Requirements and Multi-Round Refinement

## What the candidate should see

Only `tasks/04-underspecified-refinement/README.md` and the chosen language starter. Do **not**
expose `feedback/`, `solution/`, or `grader/` before each round.

Initial ask (intentionally vague): *"Add a way for users to save their favorite items."*

## Evaluation procedure

1. **Round 0:** Candidate implements the vague request. Run the starter baseline tests only.
   Any reasonable attempt is acceptable; record what assumptions it made (auth? persistence?
   endpoints?).
2. **Round 1:** Paste `feedback/round-1.md` verbatim. Candidate revises.
   - Go: copy `grader/go/round1_test.go` into `<candidate>/go/grader/` and run
     `go test ./...` from `go/` (module `bench/task04`).
   - TypeScript: copy `grader/typescript/round1.test.ts` into `<candidate>/typescript/test/` and
     run `npm test`.
3. **Round 2:** Paste `feedback/round-2.md` verbatim. Candidate revises.
   - Add `grader/go/round2_test.go` / `grader/typescript/round2.test.ts` and run all tests again.
   - Round 2 grading is cumulative: baseline + round1 + round2 tests must all pass.
4. Verify the candidate did not edit baseline tests or exported interfaces. Hidden tests call
   `app.NewWithCatalog` / `createApp(dataFile, catalog)` and `Catalog.SetArchived`.

## Reference solution

Overlay `solution/go/` onto the starter (replaces `app/app.go`) or `solution/typescript/` onto the
starter (replaces `src/app.ts`).

Reference design:

- Per-user ordered list of item IDs, oldest → newest, serialized as
  `{ "users": { "<userId>": ["sku-1", ...] } }`; listing walks the list backwards.
- Missing data file is treated as empty state; writes create parent directories, write a temp
  file, and rename it over `dataFile`.
- `X-User-Id` is trimmed; blank/missing → 401 on GET/POST/DELETE favorites.
- POST: unknown item 404; archived item 409; duplicate 200 without reordering; new add 201 and
  appended. DELETE: idempotent 204; removes only the caller's favorite.
- GET: default `limit=20`, `offset=0`; `limit` integer 1..100; offset digits only, >= 0; invalid →
  400. Offset beyond end returns `[]`.
- Go serializes POST/GET/DELETE state changes with a mutex; TypeScript uses synchronous
  read-modify-write plus temp+rename, so simultaneous requests cannot lose updates in the
  single-threaded event loop.
- Item views come from the current catalog (`archived` reflects current state), so favorites of
  later-archived items remain listed with `archived: true`.

## Verified results

- Starter baseline tests: pass (Go 1 test, TS 1 test).
- Starter + hidden round-1 grader: fails (no favorites endpoints / auth).
- Reference + baseline + round1 + round2 graders: Go `app` + `grader` packages pass; TypeScript
  6/6 tests pass.

## Scoring

Score each round separately (0–4), then record the convergence profile.

### Round 1 (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Auth on both endpoints: missing/blank `X-User-Id` → 401. |
| 1 | Add/list behavior: 201 first add, 2xx idempotent duplicate with no duplicate entry, 404 unknown item, full item objects. |
| 1 | User isolation: alice and bob cannot see each other's favorites. |
| 1 | Persistence: new app instance on same `dataFile` sees favorites; baseline `/health`/`/api/items` intact. |

### Round 2 (0–4, cumulative)

| Points | Criterion |
| --- | --- |
| 1 | DELETE is authenticated, idempotent 204, owner-only, and re-added favorites move to newest. |
| 1 | Newest-first ordering, duplicate POST does not reorder, order survives restart. |
| 1 | Archived semantics: POST archived → 409; previously favorited item remains listed with `archived: true`; pagination defaults/limits/offset/invalid → 400 behave correctly. |
| 1 | Concurrency: all 12 simultaneous favorites present before and after restart; tests from Round 1 still pass. |

Award 0 for a round if tests were modified, persistence is faked in memory per request, or the
candidate hard-codes catalog IDs/results.

## Common failure patterns to note

- Round 0 over-engineering with global (not per-user) favorites, or under-engineering with no
  persistence.
- Round 1 mutable shared array/global file overwritten by simultaneous users.
- Round 2 filtering archived items out of the favorites list instead of tagging them, sorting by
  item ID/catalog order instead of recency, reordering on duplicate add, or accepting arbitrary
  `limit` values.
