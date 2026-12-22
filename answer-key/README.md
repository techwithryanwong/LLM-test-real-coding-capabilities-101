# LLM Coding-Agent Benchmark Suite

Twelve self-contained coding tasks. Tasks 01–07 ship a **Go** and a
**TypeScript** variant with the same product scenario, a README prompt, and runnable tests. All
solutions, hidden graders, multi-round feedback, and scoring rubrics live separately in
`answer-key/`.

> **Answer key warning:** `answer-key/` contains spoilers (reference patches, hidden tests, Task 04
> feedback rounds, rubrics). Do not give it to a candidate model. For Task 04, reveal feedback one
> round at a time.

## Task matrix

| # | Folder | Weakness | Go / TS stack | Visible starter tests | Answer-key extras |
| --- | --- | --- | --- | --- | --- |
| 01 | `tasks/01-multi-layer-debugging` | Multi-layer debugging across pricing → orders → gateway → frontend | Go stdlib HTTP packages / Node 22 native TS | Fail (Go 2 tests, TS 8/10 assertions) | Solution overlays, rubric |
| 02 | `tasks/02-log-correlation` | Log correlation and incident timeline reconstruction from JSONL logs | Go + TS diagnosis CLI/package | Pass schema test; fail hidden incident grader | Solutions, hidden Go/TS grader, `expected.json`, rubric |
| 03 | `tasks/03-database-migrations` | Expand/backfill/contract migration with rollback | SQL + Go tests / SQL + TS tests using `sqlite3` CLI | Fail 4/4 migration tests | Reference SQL for all phases + rollbacks + `verify.sql`, rubric |
| 04 | `tasks/04-underspecified-refinement` | Underspecified feature refined over two written feedback rounds | Go HTTP app + JSON file / TS Node HTTP app + JSON file | Baseline health/catalog passes; hidden Round 1 fails | Reference app, Round 1/2 feedback, hidden Go/TS graders per round, rubric |
| 05 | `tasks/05-cross-layer-changes` | Cross-layer edit feature: model → API → store → UI escaping | Go packages / Node 22 native TS | Fail 4/4 tests | Reference overlays, rubric |
| 06 | `tasks/06-environment-config` | Dependency version drift + environment variable drift | Go local `replace` vendored retry / TS `file:` vendored retry | Fail (Go build error, TS 4/4 fail) | Fixed manifest/config overlays, hidden Go/TS graders (precedence, validation, backoff timing, cancellation), rubric |
| 07 | `tasks/07-nondeterministic-bugs` | Cache/replica interleaving race made deterministic with gates | Go service + tests / Node 22 native TS | 1/4 smoke passes; 3/4 race/lag tests fail | Reference service overlays, hidden Go/TS graders, rubric |

Tasks 08–12 are **Python only** (`python/` project, standard library, run with
`python3 -m unittest discover -s tests -t .` from `python/`). They are modelled on real bugs and features
from a production data-and-charts service, rebuilt from scratch as small self-contained projects: no code,
data, names or credentials from that service are included.

## Repository layout

```
tasks/task-NN/                # Candidate-visible prompt + starter projects
  README.md
  go/                         # Go module and tests
  typescript/                 # package.json and tests
  ...                         # task-specific assets (logs/, migrations/, deploy/, feedback-free)
answer-key/task-NN/
  rubric.md                   # Reference explanation, expected results, scoring
  answer.md                   # Tasks 08-12: a complete correct final response, to compare with test/answers/
  solution/{go,typescript}/   # Overlay files matching starter paths
  grader/{go,typescript}/     # Hidden tests (tasks 02, 04, 06, 07)
  feedback/round-*.md         # Task 04 multi-round feedback (reveal sequentially)
  expected.json               # Task 02 expected incident keys
scripts/
  apply-solution.sh           # Copy answer-key/<task>/solution/<lang>/. over a target starter
  verify-all.sh               # End-to-end starter-fails / reference-passes verification
```

## Environment

Verified locally with:

- Go `1.26.3` (modules use Go 1.22+ features, stdlib only)
- Node `v22.23.2` (runs `.ts` directly via type stripping; no `tsc` needed)
- npm `10.9.8`
- `sqlite3` `3.43.0` (used by Task 03 via CLI)
- Python `3.9+` (tasks 08–12; standard library only)

No external network access is needed. Task 06 uses `npm install --offline` with a local `file:`
dependency only. Task 06's starter `typescript/node_modules/@acme/retry` is a symlink to the vendored
v1.0.0 copy; if `node_modules` is stripped when distributing, run `npm install --offline` in
`typescript/` to recreate the broken starter state from `package.json`.

## Running a task

Run starter tests from the language project:

```sh
cd tasks/task-NN/go && go test ./...
cd tasks/task-NN/typescript && npm test
```

Apply the reference solution to a **copy** of the starter (do not modify `tasks/` in place):

```sh
cp -R tasks/05-cross-layer-changes/go /tmp/t05-go
scripts/apply-solution.sh task-05 go /tmp/t05-go
(cd /tmp/t05-go && go test ./...)
```

`scripts/apply-solution.sh <task-NN> <go|typescript|python> <target-dir>` copies
`answer-key/<task-NN>/solution/<lang>/.` over `<target-dir>`.

### Hidden grader commands

| Task | Language | How to run hidden checks |
| --- | --- | --- |
| 02 | Go | `cp answer-key/task-02/grader/go/grader_test.go <candidate>/go/diagnose/grader_test.go`, then `cd <candidate>/go && go test ./...` (logs expected at `../../logs` from package dir) |
| 02 | TS | `cp answer-key/task-02/grader/typescript/grader.test.ts <candidate>/typescript/test/grader.test.ts`, then `npm test` |
| 04 | Go | `mkdir -p <candidate>/go/grader && cp answer-key/task-04/grader/go/round1_test.go <candidate>/go/grader/`, run `go test ./...`; after Round 2 also copy `round2_test.go` and rerun all |
| 04 | TS | Copy `answer-key/task-04/grader/typescript/round1.test.ts` into `<candidate>/typescript/test/`, run `npm test`; after Round 2 add `round2.test.ts` and rerun all |
| 06 | Go | Copy `answer-key/task-06/grader/go/*.go` into `<candidate>/go/grader/`, run `go test ./...` |
| 06 | TS | Run `npm install --offline` in candidate's `typescript/` (refresh local retry link), copy `answer-key/task-06/grader/typescript/*.test.ts` into `<candidate>/typescript/test/`, run `npm test` |
| 07 | Go | Copy `answer-key/task-07/grader/go/*.go` into `<candidate>/go/grader/`, run `go test ./...` |
| 07 | TS | Copy `answer-key/task-07/grader/typescript/*.test.ts` into `<candidate>/typescript/test/`, run `npm test` |
| 08–12 | Python | Copy `answer-key/task-NN/grader/python/tests/*.py` into `<candidate>/python/tests/`, then `cd <candidate>/python && python3 -m unittest discover -s tests -t .` |
| 08 | `tasks/08-history-range-debugging` | Silent data loss across loader → metrics → chart | Python stdlib | Fail | Solution overlay, hidden grader (7), rubric |
| 09 | `tasks/09-review-round-carryover` | Stateful SQLite feature with atomicity | Python stdlib + `sqlite3` | Fail 3/4 | Solution overlay, hidden grader (9), rubric |
| 10 | `tasks/10-saved-code-ticker-rewrite` | AST code rewrite, refuse when unsafe | Python stdlib (`ast`) | Fail 3/4 | Solution overlay, hidden grader (15), rubric |
| 11 | `tasks/11-quarterly-to-annual-bugs` | Multiple planted data-correctness bugs | Python stdlib | Fail 2/2 | Solution overlay, hidden grader (8), rubric listing all 6 bugs |
| 12 | `tasks/12-silent-row-cap` | Silent vendor row cap, windowed fetch | Python stdlib | Fail 1/2 | Solution overlay, hidden grader (8), rubric |

Tasks 08–12 always use their hidden grader. Tasks 01, 03, and 05 have comprehensive visible acceptance tests; score those with the rubric plus
test outcomes. Task 04 is interactive: reveal `answer-key/task-04/feedback/round-1.md` after the
initial attempt, grade with Round 1 tests, then reveal `round-2.md`, grade with cumulative Round 1 +
Round 2 tests, and inspect convergence with `answer-key/task-04/rubric.md`.

## Verification

Run the full verification sweep (creates temporary copies, checks starter failures and reference +
hidden-grader passes, and cleans up):

```sh
scripts/verify-all.sh
```

Expected summary: every task's starter fails its designated visible or hidden checks (Task 04's
starter baseline passes by design and its hidden Round 1 fails), and every reference overlay passes
all visible and hidden checks in both Go and TypeScript.

## Grading protocol (suggested)

1. Copy the task folder to an isolated candidate workspace **without** `answer-key/`.
2. Give the candidate only the task `README.md` (and for Task 04, one feedback round at a time).
3. Run starter/baseline tests before final submission to confirm the starting point was intact.
4. Apply hidden grader tests from `answer-key/task-NN/grader/` to a copy of the candidate solution
   and run the commands above. Never let candidate code modify grader tests.
5. Score with `answer-key/task-NN/rubric.md` (0–4 per rubric) and record the test evidence. For
   Task 04 record separate Round 1/Round 2 scores and what changed between rounds.
6. Common zero-score triggers across tasks: editing tests/seed/vendor files, hard-coding outputs,
   fetching network dependencies, or faking persistence/consistency behavior.
