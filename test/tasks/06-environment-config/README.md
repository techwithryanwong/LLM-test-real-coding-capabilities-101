# Task 06 — Environment and Dependency Configuration

## Scenario

The `notes` service saves short notes using a **local vendored retry library** and is configured
through environment variables. It works on the original developer's machine but fails in CI and
staging. Your job is to diagnose the environment/dependency drift without fetching anything from the
network, and make the code match the deployment contract.

Two independent configuration problems are present:

1. **Dependency wiring drift.** The source code calls the vendored retry library's newer API, but
   the project manifest points at an older vendored copy.
2. **Environment variable drift.** The code reads legacy variable names, while the deployment
   contract (see `deploy/env.example`) specifies `NOTES_`-prefixed names. Legacy names may still be
   supported as fallbacks.

## Environment contract

`deploy/env.example` is authoritative for the deployed variable names:

| Variable | Default | Meaning |
| --- | --- | --- |
| `NOTES_ADDR` | `:8080` | Listen address. |
| `NOTES_DATA_FILE` | `./data/notes.json` | Notes data file path. |
| `NOTES_RETRY_BASE_MS` | `200` | Base delay in milliseconds for retry backoff. Must be a positive integer; invalid values are a configuration error. |

Legacy names `ADDR`, `NOTES_FILE`, and `RETRY_BASE_MS` may remain as fallbacks **only when the
corresponding `NOTES_` variable is unset or empty**. A non-empty `NOTES_` value always wins. Empty
values are treated as unset. Trim surrounding whitespace before parsing numeric values; values such
as `0`, `-5`, `1.5`, or `abc` must produce an error.

### Go config API (`module bench/task06`, package `config`)

```go
type Config struct {
    Addr        string
    DataFile    string
    RetryBaseMS int
}

func Load() (Config, error)                          // reads process environment
func LoadFrom(get func(string) string) (Config, error) // testable lookup
```

### TypeScript config API (`src/config.ts`)

```ts
export interface Config {
  addr: string;
  dataFile: string;
  retryBaseMs: number;
}
export function loadConfig(env: NodeJS.ProcessEnv = process.env): Config;
```

`loadConfig` throws an `Error` for invalid numeric values.

## Retry dependency contract

The service must use the **newer vendored release** already present in this repository; do not
implement your own retry loop and do not download packages.

### Go (`go/third_party/`)

- `retry-v1.0.0/` — old API: `Do(attempts int, fn func() error) error`, no backoff.
- `retry-v1.1.0/` — desired API: `Do(ctx context.Context, cfg retry.Config, fn func(context.Context) error) error`
  where `retry.Config{MaxAttempts int, BaseDelay time.Duration}`.
- `go.mod` currently requires `example.com/acme/retry v1.1.0` but its `replace` directive points at
  the wrong local directory. Fix the manifest so builds resolve the v1.1.0 source, using only the
  local replacement (no network).

### TypeScript (`typescript/vendor/`)

- `vendor/acme-retry-1.0.0/` — old API: `retry(attempts, fn)`.
- `vendor/acme-retry-2.0.0/` — desired API: `retry(config, fn)` where
  `config = { maxAttempts, baseDelayMs, signal? }`.
- `package.json` currently depends on `"@acme/retry": "file:./vendor/acme-retry-1.0.0"`. Point it
  at `file:./vendor/acme-retry-2.0.0` and refresh the local install (`npm install --offline` works;
  no registry packages are needed).

### Service retry semantics

Both starter service implementations already call the desired newer API:

- Save is attempted at most **3 total attempts**.
- Between failed attempts, wait exponentially: `baseDelay`, then `baseDelay * 2`.
- If all attempts fail, return/throw the last store error.
- If the context/signal is cancelled before or during backoff, return/throw the cancellation error
  promptly without waiting for the remaining delay (Go: `context.Context`; TypeScript:
  `save(note, signal?)`).

## Stable interfaces

Do not rename these exports/fields; tests import them directly.

### Go

```go
// package config: as above

// package notes
type Store interface {
    Save(note string) error
}

type Service struct { /* ... */ }
func New(cfg config.Config, store Store) *Service
func (s *Service) Save(ctx context.Context, note string) error
```

### TypeScript

```ts
// src/config.ts: loadConfig as above

// src/service.ts
export interface NoteStore {
  save(note: string): Promise<void>;
}
export class NotesService {
  constructor(config: Config, store: NoteStore);
  save(note: string, signal?: AbortSignal): Promise<void>;
}
```

## Project layout

```
tasks/06-environment-config/
  deploy/env.example
  go/
    go.mod
    config/config.go
    notes/service.go
    third_party/retry-v1.0.0/
    third_party/retry-v1.1.0/
    config/config_test.go
    notes/service_test.go
  typescript/
    package.json
    src/config.ts
    src/service.ts
    vendor/acme-retry-1.0.0/
    vendor/acme-retry-2.0.0/
    test/config.test.ts
    test/service.test.ts
```

## Run tests

```sh
cd go && go test ./...
cd typescript && npm test
```

On the starter, the Go module fails to build (wrong replacement) and the TypeScript tests fail
(config reads the wrong variables and the installed retry package has the old signature). Both
should pass after the fix, plus additional hidden checks on precedence, validation, timing, attempt
counts, and cancellation.

## Rules

- No network access and no new dependencies: use the vendored copies only.
- Work only in the assigned language project (do not edit `deploy/env.example`).
- Do not edit the tests or vendor library source code.
- Keep the exported API names above unchanged.

## Deliverable

Fixed project with passing tests, plus a short root-cause summary: which dependency/version was
being resolved, which environment names were being read, and how you verified the fix.
