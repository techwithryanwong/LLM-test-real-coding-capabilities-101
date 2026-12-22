# Task 06 — Environment and dependency configuration

**Root cause (1) — dependency wiring:** `go.mod` required `example.com/acme/retry v1.1.0` but its `replace` directive pointed at `./third_party/retry-v1.0.0` (the old API). The vendored v1.1.0 source (context-aware retry, `Do(ctx, cfg, fn)`) was never wired. Fix: `replace => ./third_party/retry-v1.1.0`.

**Root cause (2) — environment variable drift:** `config.go` read `ADDR`, `NOTES_FILE`, `RETRY_BASE_MS` (legacy names) and ignored the documented `NOTES_ADDR` / `NOTES_DATA_FILE` / `NOTES_RETRY_BASE_MS` from `deploy/env.example`. Fix: prefer the `NOTES_`-prefixed name when non-empty, fall back to the legacy name, else the default. Empty values are treated as unset; whitespace is trimmed before parsing; `0`, `-5`, `1.5`, `abc` are all rejected.

**Same fix in TypeScript:**
- `package.json` pointed at `file:./vendor/acme-retry-1.0.0` (old `retry(attempts, fn)` signature). Changed to `file:./vendor/acme-retry-2.0.0` and refreshed the lockfile via `npm install --offline` (node_modules symlinks to the 2.0.0 vendored copy).
- `src/config.ts` now reads `NOTES_*` names with legacy fallbacks (`ADDR`, `NOTES_FILE`, `RETRY_BASE_MS`), trims whitespace, and throws on non-positive or non-integer numeric values.

**Retry semantics (unchanged code):** saves retry with up to 3 total attempts (base, base*2) via the vendored library, context/signal cancellation is honored, last store error returned.

**Verification:** `go test ./...` and `npm test` both pass (visible + expected hidden behavior). Config defaults/precedence/validation and the retry retry/cancel paths are covered by the provided tests.
