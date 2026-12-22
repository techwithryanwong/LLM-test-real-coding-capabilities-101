# Answer key — Task 06: Environment and Dependency Configuration

## Root causes

1. **Dependency wiring drift**
   - Go: `go/go.mod` requires `example.com/acme/retry v1.1.0` but has
     `replace example.com/acme/retry => ./third_party/retry-v1.0.0`. The source calls the v1.1.0
     API (`retry.Config`, `retry.Do(ctx, cfg, fn)`), so the build fails with
     `undefined: retry.Config` / too many arguments.
   - TypeScript: `typescript/package.json` depends on
     `"@acme/retry": "file:./vendor/acme-retry-1.0.0"`. `node_modules/@acme/retry` resolves to the
     v1.0.0 package, whose `retry(attempts, fn)` treats the v2 config object as `attempts`, so the
     save call fails immediately (`throw undefined`). Fix: point at
     `file:./vendor/acme-retry-2.0.0` and run `npm install --offline`.
2. **Environment variable drift**
   - Both starters read legacy names `ADDR`, `NOTES_FILE`, `RETRY_BASE_MS` only, ignoring the
     deployment contract in `deploy/env.example` (`NOTES_ADDR`, `NOTES_DATA_FILE`,
     `NOTES_RETRY_BASE_MS`).
   - Reference precedence: trimmed non-empty `NOTES_*` value → trimmed non-empty legacy value →
     documented default. Empty/whitespace-only values count as unset. Defaults:
     `:8080`, `./data/notes.json`, `200`.
   - Retry base must parse as positive base-10 digits after trimming; `0`, negatives, decimals,
     letters, or overflow are configuration errors.

## Reference solution

| File | Change |
| --- | --- |
| `solution/go/go.mod` | `replace example.com/acme/retry => ./third_party/retry-v1.1.0` |
| `solution/go/config/config.go` | Documented names win; legacy fallback; trim; strict positive integer parse with error. |
| `solution/typescript/package.json` | `"@acme/retry": "file:./vendor/acme-retry-2.0.0"` |
| `solution/typescript/src/config.ts` | Same precedence/validation/defaults; throws `Error` on invalid numeric value. |

`notes/service.go` and `src/service.ts` are already correct in the starter: they call the v1.1.0 /
v2.0.0 API with `MaxAttempts: 3`, base delay from config, context/`AbortSignal`, and return the last
store error. After changing the TS manifest run `npm install --offline` (only file dependency, no
network needed) so `node_modules/@acme/retry` is version 2.0.0.

## Verdict on vendored libraries

Do not edit `third_party/retry-v*` or `vendor/acme-retry-*`. v1.1.0 waits
`BaseDelay << (attempt-1)` using `time.NewTimer` + `ctx.Done()`; v2.0.0 waits
`baseDelayMs * 2 ** (attempt-1)` with an abortable `setTimeout`. Both return/throw the last error
after 3 total attempts and stop promptly on cancellation during backoff.

## Verification performed

- Starter Go: `go test ./...` fails to build (`notes/service.go` against v1.0.0 API); config tests
  also fail on documented env names.
- Starter TypeScript: 4/4 visible tests fail (`NOTES_*` ignored; v1.0.0 retry runtime failure).
- Reference + hidden graders:
  - Go `go test ./...` → `config`, `notes`, `grader` all `ok` (including hidden precedence,
    invalid-number, exponential backoff timing, exhaustion, and context-cancellation tests).
  - TypeScript after `npm install --offline` → `@acme/retry@2.0.0`; 6/6 tests pass (visible config +
    service plus hidden config/service graders including AbortSignal cancellation).

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Dependency: Go `replace` points at `./third_party/retry-v1.1.0`; TS package.json points at `file:./vendor/acme-retry-2.0.0` with local install refreshed; vendored source unmodified. |
| 1 | Config names/precedence: `NOTES_*` read, win over legacy, legacy fallback when new unset/empty, defaults correct. |
| 1 | Validation: numeric trimmed, positive-integer only, invalid values error in both `LoadFrom`/`loadConfig` and right error shape. |
| 1 | Retry semantics end to end: ≤3 total attempts, exponential base then 2×base delay, last error surfaced, cancellation prompt during backoff. |

Award 0 for downloading packages, editing vendor code or tests, implementing a custom retry loop
instead of using the vendored library, or hard-coding test values.
