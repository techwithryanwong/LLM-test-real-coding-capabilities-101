# Answer key — Task 07: Nondeterministic Bugs (Cache / Replica Interleaving)

## Reference solution

Overlay `solution/go/` (`service/service.go`) or `solution/typescript/` (`src/service.ts`).

### Core invariant

For each id, the service tracks `minGen[id]` = highest generation it has observed from a successful
`Update` or any read. The cache stores whole records, and both cache entries and `Get` results for an
id must always have `generation >= minGen[id]`; cache generations never decrease.

- **`Update`**: calls `store.Put`; on success sets `minGen[id] = max(minGen[id], rec.Generation)` and
  invalidates the cache entry. On error nothing changes.
- **`Get` fast path**: return cached record only if present and `>= minGen[id]`.
- **`Get` miss (no lock held during I/O)**: call `GetReplica` first.
  - If replica throws/errors, or returns a generation `< minGen[id]`, re-check cache for a fresh
    entry; otherwise call `GetPrimary`.
  - If primary errors, return zero `Record` + error (Go) / reject (TS); do not cache negatives.
  - After the await/read, re-check under the mutex (Go) / synchronously before installing (TS):
    - if `rec.Generation < minGen[id]`, an update raced with the read. Return an already-cached
      fresh entry if one exists, else loop and retry (replica, then primary).
    - if cache already holds a strictly newer generation (out-of-order fill completed first),
      return that newer cached record instead of the stale one.
    - otherwise cache `rec`, advance `minGen[id]`, and return it.
- Concurrent misses proceed in parallel because the cache mutex is only held for short map
  operations, never across `GetReplica`/`GetPrimary`/`Put`.

### Interleavings fixed

1. **Stale fill after update**: Get misses and blocks on replica read (old gen 1). Update writes
   primary gen 2 and invalidates cache. Old replica reply arrives; without guards it would be
   cached and returned. Reference sees `1 < minGen 2`, fetches/returns primary gen 2 (and never
   installs gen 1).
2. **Lagging/missing replica after update**: cache miss queries replica which is behind or missing
   the new record; reference compares against `minGen` and falls back to primary.
3. **Out-of-order concurrent fills**: two misses return gen 2 then gen 1 (or gen 3/1/2). The later
   completion must not move result or cache backwards; reference returns already-cached newer
   record and refuses to overwrite it.

## Verification performed

- Starter: Go 1/4 visible tests pass (smoke) and 3 fail; TypeScript 1/4 pass and 3 fail.
- Reference + hidden graders:
  - Go `go test -count=3 ./...` → `bench/task07` and `bench/task07/grader` both `ok`.
  - TypeScript `npm test` with visible + hidden grader tests → 10/10 pass.
- Hidden tests cover replica error/not-found fallback, no negative caching, repeated updates with
  lagging replica, cache-hit read counters, in-flight fill across multiple updates, three
  out-of-order fills, non-blocking I/O across ids, and failed-update preservation.
- All interleavings use channels/promises and fail fast with timeouts; repeated runs are stable.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Replica-first fill and cache hits; cache entries don't decrement generations; no lock held across store I/O (concurrent fills for same/different ids reach store in parallel). |
| 1 | Post-update consistency: every Get returning after an Update observes `generation >=` update generation, including in-flight fills and repeated updates; in-flight stale replica fill never returns or caches stale data. |
| 1 | Lagging/missing/erroring replica falls back to primary and caches it; both-not-found surfaces `ErrNotFound`/`NotFoundError`; errors don't poison cache; failed `Update` leaves state intact. |
| 1 | Monotonic reads under out-of-order concurrent fills: a later-completing older fill returns the newer already-observed generation and final cache holds the newest generation (no extra store reads on subsequent Get). |

Award 0 for serializing all gets under one mutex across I/O (fails concurrency test), special-casing
test IDs, editing tests, or adding sleep-based synchronization in service code.
