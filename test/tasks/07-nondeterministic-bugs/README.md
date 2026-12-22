# Task 07 — Nondeterministic Bugs (Cache / Replica Interleaving)

## Scenario

`ProfileService` is a read-through cache in front of a primary store and a lagging read replica.

- Writes (`Update`) go to the primary; replication to the replica is asynchronous, so the replica can
  temporarily return an older `Generation` (or `not found` for a newly created record).
- Every write increments the record's `Generation` by 1 in the primary.
- `Get` is supposed to serve from cache when possible and fill cache misses from the replica first.

The starter passes the simple smoke test, but fails under interleavings that happen in production:
an in-flight replica fill can overwrite/invalidate cache state after a newer write, and reads can
observe a stale replica after an update. The bugs are real races, but the tests make them
**deterministic** with gates/channels: no timing sleeps or probabilistic loops are needed.

## Stable interfaces

### Go (`module bench/task07`, package `service` in `go/service/`)

```go
var ErrNotFound = errors.New("not found")

type Record struct {
    ID         string `json:"id"`
    Name       string `json:"name"`
    Generation int64  `json:"generation"`
}

type Store interface {
    GetPrimary(ctx context.Context, id string) (Record, error)
    GetReplica(ctx context.Context, id string) (Record, error)
    Put(ctx context.Context, id, name string) (Record, error) // create/update in primary; increments Generation
}

type Service struct { /* ... */ }
func New(store Store) *Service
func (s *Service) Get(ctx context.Context, id string) (Record, error)
func (s *Service) Update(ctx context.Context, id, name string) (Record, error)
```

### TypeScript (`src/service.ts`)

```ts
export interface ProfileRecord {
  id: string;
  name: string;
  generation: number;
}

export class NotFoundError extends Error {}

export interface ProfileStore {
  getPrimary(id: string): Promise<ProfileRecord>; // rejects with NotFoundError if absent
  getReplica(id: string): Promise<ProfileRecord>; // rejects with NotFoundError if absent
  put(id: string, name: string): Promise<ProfileRecord>;
}

export class ProfileService {
  constructor(store: ProfileStore);
  get(id: string): Promise<ProfileRecord>;
  update(id: string, name: string): Promise<ProfileRecord>;
}
```

`Store` errors: `ErrNotFound`/`NotFoundError` means the record does not exist in that store; any
other error is a transient/unavailable error. Do not change these exported names or signatures.

## Required behavior

1. **Replica-first cache fill.** On a cache miss, read `GetReplica` first. A record from the replica
   may be cached and returned when it is fresh enough. A cache hit must not call either store.
2. **Read-your-writes and monotonic reads.** After `Update` returns generation `N`, every `Get` that
   returns afterwards must return a generation `>= N` — including a `Get` that was already in flight
   before the update. Likewise, once any `Get` has returned generation `G` (or the service has
   observed `G` from an update), no later-completing `Get` may return a generation `< G`. If a
   replica response is behind the service's highest known generation, fall back to `GetPrimary`.
3. **Lagging/missing replica fallback.** If the replica is behind, returns `ErrNotFound`/throws
   `NotFoundError`, or returns another error, but the primary has a current record, `Get` must fall
   back to the primary, return that record, and cache it. If the primary also reports not found,
   return the not-found error (`errors.Is(err, ErrNotFound)` / `NotFoundError`). Do not cache
   negative results.
4. **No stale cache poisoning.** A cache fill that started before an `Update` (or before a newer
   fill completed) must not overwrite the cache with an older generation or cause `Get` to return
   stale data after the update/newer read. Cache generations for an id must never move backwards.
5. **Concurrent fills.** Do not hold the service's cache lock/mutex while performing store I/O.
   Concurrent cache misses (for the same or different ids) may proceed in parallel, and their
   completions may arrive in any order; the service must still satisfy rules 2–4.
6. **Update semantics.** `Update(ctx, id, name)` calls `store.Put`, returns its record, and makes the
   new generation the service's minimum required generation for that id. On `Put` error, return the
   error without corrupting existing cache/min-generation state. Cache invalidation or write-through
   on update is an implementation choice as long as the rules above hold.
7. **Context / errors.** Propagate `ctx`/no signal in TS to store calls. When returning an error from
   `Get`, return a zero `Record` (Go) / reject the promise (TS); do not poison cache.

## Starter behavior

`go/service/service.go` and `src/service.ts` implement a naive cache: hit → return; miss →
`GetReplica` → store in cache; `Update` → `Put` → delete cache entry. It has no generation tracking,
no primary fallback, and no protection against out-of-order fills, so interleaving tests fail.

## Run tests

```sh
cd go && go test ./...
cd typescript && npm test
```

Starter: smoke test passes, deterministic race/lag tests fail. Fix `service/service.go` or
`src/service.ts` only; keep the public interfaces above.

## Rules

- Work only in the assigned language project; no external dependencies.
- Do not edit tests, add sleep-based workarounds, or special-case test IDs/stores.
- Fix the concurrency/consistency logic, not the symptom.

## Deliverable

Working service + tests passing, plus a short explanation of the interleaving that caused stale
reads and the invariant your fix maintains (and where it is enforced).
