# Real-Bug LLM Benchmark

## What we're trying to achieve

We want to measure whether an LLM coding agent can actually **fix real, messy, edge-case bugs** -
the kind that slip past unit tests, live across service boundaries, hide behind stale config, or only
show up under a race condition. Not whether it can recall a known solution from training data.

Every task in this suite is a self-contained, runnable Go + TypeScript codebase built around a
realistic failure mode. A candidate gets a bug report or a feature prompt, the starter code, and
runnable tests. The job is to diagnose the root cause and fix it - without editing the tests, hard-
coding outputs, or faking behavior.

## Why most LLM benchmarks are flawed

Most public coding benchmarks are **contaminated by design**:

- **They train against the test.** Model labs benchmark on public datasets (SWE-bench, HumanEval,
  LeetCode, etc.), then tune on the failures, then benchmark again. Once a task has been seen and
  optimized against, it measures memorization, not problem-solving.
- **The tests are synthetic.** Small, self-contained puzzles with a single clear "right answer" and
  no ambiguity. Real engineering rarely looks like that.
- **They test the patch, not the debugging.** A high pass rate on a known bug tells you nothing about
  whether an agent can trace a `$NaN` total across a gateway, a pricing service, and an orders store
  from a symptom with no stack trace.
- **They reward test-fitting.** Public benchmarks leak their tests. Agents (and the humans tuning
  them) learn to make failing assertions green - including by special-casing inputs. In real life,
  that's the bug.
- **They measure the wrong difficulty.** LeetCode-style algorithmic difficulty is not the same as
  engineering difficulty: underspecified requirements, changing constraints across feedback rounds,
  dependency drift, non-deterministic races, and knowing *where* to look.

The result is benchmark saturation: scores go up, but the scores stop telling you anything useful.

## What we do instead

We collect **real edge-case bugs** and turn them into reproducible coding tasks, then ask the AI to
fix them under the same rules a real engineer would face:

- **Diagnose from symptoms, not failing line numbers** - e.g. an occasional `$NaN` total where every
  HTTP response is `200`.
- **Follow contracts across layers** - model → API → store → UI, or pricing → orders → gateway →
  frontend. A fix at the wrong boundary is not a fix.
- **Handle genuine ambiguity** - underspecified features refined over multiple rounds of written
  feedback, where the correct answer changes as requirements arrive.
- **Fix the environment, not just the code** - dependency version drift, vendored libraries,
  stale environment variables, and deployment-contract mismatches.
- **Make races deterministic** - cache/replica interleaving bugs tested with explicit gates instead
  of flaky sleeps, so consistency behavior actually gets verified.
- **Keep the tests honest** - candidates may not edit provided tests, seed data, vendor libraries,
  or task assets. Hidden graders live separately in `answer-key/` and are only applied after
  submission. Hard-coded outputs and faked persistence or consistency score zero.

## The task suite

Thirteen tasks. Tasks 01–07 each have a Go and a TypeScript variant of the same product scenario; tasks 08–13 are Python only:

| # | Folder | Focus |
| --- | --- | --- |
| 01 | `test/tasks/01-multi-layer-debugging` | Debugging across pricing → orders → gateway → frontend |
| 02 | `test/tasks/02-log-correlation` | Incident timeline reconstruction from production JSONL logs |
| 03 | `test/tasks/03-database-migrations` | Expand/backfill/contract migration with rollback and no downtime |
| 04 | `test/tasks/04-underspecified-refinement` | Underspecified feature refined over two feedback rounds |
| 05 | `test/tasks/05-cross-layer-changes` | Cross-layer feature edit: model → API → store → UI escaping |
| 06 | `test/tasks/06-environment-config` | Dependency version drift + environment variable drift |
| 07 | `test/tasks/07-nondeterministic-bugs` | Cache/replica interleaving race made deterministic with gates |
| 08 | `test/tasks/08-history-range-debugging` | Silent data loss across loader → metrics → chart (Python) |
| 09 | `test/tasks/09-review-round-carryover` | Stateful SQLite feature: move review items between rounds, atomic (Python) |
| 10 | `test/tasks/10-saved-code-ticker-rewrite` | AST rewrite of saved code, refuse when unsafe (Python) |
| 11 | `test/tasks/11-quarterly-to-annual-bugs` | Six planted data-correctness bugs: fiscal years, restatements, rescaling (Python) |
| 12 | `test/tasks/12-silent-row-cap` | Vendor silently caps rows; windowed fetch with cut-off detection (Python) |
| 13 | `test/tasks/13-chart-controls-incident` | Multi-layer incident: patcher, checks, client cap and controls; refuse-not-force trap; graded on 2,066 redraws (Python) |

## Repository layout

```
README.md        # This file - mission and approach
test/            # Candidate-visible benchmark suite
  README.md      # Task matrix, environment, rules, how to run
  tasks/         # One self-contained folder per task (Go + TypeScript + assets)
  scripts/       # verify-all.sh - starter-fails / reference-passes sweep
answer-key/      # SPOILERS - reference solutions, hidden graders, feedback rounds, rubrics
  README.md      # Grading protocol, hidden grader commands, verification
```

> **Note:** `answer-key/` contains spoilers. Never give it to a candidate model, and reveal Task 04
> feedback one round at a time.

## How it's evaluated

1. Copy the task folder into an isolated candidate workspace **without** `answer-key/`.
2. Give the candidate only the task `README.md` (and for Task 04, one feedback round at a time).
3. Confirm the starter state is intact by running the starter tests before submission.
4. Apply hidden grader tests from `answer-key/task-NN/grader/` to a copy of the submission and run
   both visible and hidden checks.
5. Score with `answer-key/task-NN/rubric.md` and record the test evidence.

See `test/README.md` for task details and `answer-key/README.md` for the full grading protocol and
verification commands. Run `test/scripts/verify-all.sh` to confirm every starter fails its
designated checks and every reference solution passes all visible and hidden checks in both
languages.
