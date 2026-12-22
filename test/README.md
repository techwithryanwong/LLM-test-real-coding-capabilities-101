# LLM Coding-Agent Benchmark Suite

Seven self-contained coding tasks, one per weakness category. Each task ships a **Go** and a
**TypeScript** variant with the same product scenario, a task README, and runnable tests.

## Task matrix

| # | Folder | Focus | Go / TS stack | Starter test status |
| --- | --- | --- | --- | --- |
| 01 | `tasks/01-multi-layer-debugging` | Multi-layer debugging across pricing → orders → gateway → frontend | Go stdlib HTTP packages / Node 22 native TS | Fails |
| 02 | `tasks/02-log-correlation` | Log correlation and incident timeline reconstruction from JSONL logs | Go + TS diagnosis CLI/package | Contract test passes; incident report incomplete |
| 03 | `tasks/03-database-migrations` | Expand/backfill/contract migration with rollback | SQL + Go tests / SQL + TS tests using `sqlite3` CLI | Fails all 4 migration tests |
| 04 | `tasks/04-underspecified-refinement` | Underspecified feature refined over two feedback rounds | Go HTTP app + JSON file / TS Node HTTP app + JSON file | Baseline health/catalog tests pass; feature not implemented |
| 05 | `tasks/05-cross-layer-changes` | Cross-layer edit feature: model → API → store → UI escaping | Go packages / Node 22 native TS | Fails all 4 tests |
| 06 | `tasks/06-environment-config` | Dependency version drift + environment variable drift | Go local `replace` vendored retry / TS `file:` vendored retry | Go build fails; TypeScript fails all 4 tests |
| 07 | `tasks/07-nondeterministic-bugs` | Cache/replica interleaving race made deterministic with gates | Go service + tests / Node 22 native TS | 1/4 smoke passes; 3/4 consistency tests fail |

## Repository layout

```
tasks/task-NN/
  README.md                   # Task prompt, contracts, rules, and deliverable
  go/                         # Go module and tests
  typescript/                 # package.json and tests
  logs/, migrations/, deploy/ # Task-specific assets where applicable
```

Every task folder is self-contained. Task 02 expects its logs under `tasks/02-log-correlation/logs/`.

## Environment

Verified locally with:

- Go `1.26.3` (modules use Go 1.22+ features, stdlib only)
- Node `v22.23.2` (runs `.ts` directly via type stripping; no `tsc` needed)
- npm `10.9.8`
- `sqlite3` `3.43.0` (used by Task 03 via CLI)

No external network access is needed. Task 06 uses `npm install --offline` with a local `file:`
dependency only. Task 06's starter `typescript/node_modules/@acme/retry` is a symlink to the vendored
v1.0.0 copy; if `node_modules` is stripped when distributing, run `npm install --offline` in
`typescript/` to recreate the starter state from `package.json`.

## Running a task

Each task's README lists the exact contracts and commands. In general:

```sh
cd tasks/task-NN/go && go test ./...
cd tasks/task-NN/typescript && npm test
```

Task 04 is interactive: produce an initial implementation from the prompt, then revise it using the
written feedback rounds supplied by the evaluator.

## Rules for candidates

- Work only in the assigned language project and keep existing exported interfaces unless the task
  README says otherwise.
- Do not edit provided tests, seed data, vendor libraries, or task assets to make tests pass.
- No external dependencies or network access.
- In your final response, summarize the root cause or design decisions and how you verified the fix.
