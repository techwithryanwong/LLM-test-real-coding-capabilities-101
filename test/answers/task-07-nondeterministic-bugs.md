# Task 07 — Non-deterministic bugs (cache / replica interleaving)

**Interleaving that caused stale reads:** the naive implementation cached on a replica fill and invalidated on Update, but did not track generations. So:
- A replica FILL started before an Update could complete after the update and install a stale generation into the cache (`s.cache[id] = staleRec`).
- A Get in flight from before an update could return the stale replica response — even though the update had already completed and the minimum known generation moved to the new one.
- No primary fallback: a lagging replica (or missing one) returned a stale/ErrNotFound record instead of falling back.

**Fix (both languages):**
- Keep two monotonic pieces of shared state, updated in short critical sections (never held across I/O): `cache` (greatest known record per id) and `minGen` (minimum required generation per id, set by Update).
- Get: if the cache hit is at/above the current minimum, return it with no store I/O. Otherwise fill from the replica, then **re-check the minimum under the lock after the I/O**; if the record is below the minimum, fall back to the primary. The primary path re-checks the minimum under the lock as well.
- Cache fills merge monotonically (never move a generation backwards); negative results are never cached.
- Update: puts to the primary, raises `minGen` for the id, deletes the cache entry for the id — so the next Get re-fills and sees the newer generation. Cache invalidation is the chosen write-through semantics.
- ErrNotFound from both stores surfaces as the not-found error (not a blank record).

**Where the invariants are enforced:** `s.cache[id]` is only ever written with a generation ≥ the previous cached generation; `s.minGen[id]` is only ever raised (never lowered). Reads return `cache[id]` unless the replica response beats the maximum known floor, in which case the primary path re-checks under lock and merges monotonically.

**Verification:** `go test ./...` and `npm test` pass — smoke, lagging-replica fallback, in-flight fill race, and out-of-order concurrent fills all pass in both languages.
