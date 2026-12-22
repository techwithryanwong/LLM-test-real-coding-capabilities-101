# Task 03 — Database Migration with Rollback and Data Integrity

## Scenario

The `customers` table stores names in `full_name TEXT NOT NULL`. Product wants to rename it to
`display_name` and change its declared type to `VARCHAR(200) NOT NULL` with a non-blank, maximum
length constraint — **without downtime or data loss**. Legacy application instances write
`full_name` while new instances write `display_name`, so the rollout must use expand → backfill →
contract with compatible triggers, plus tested rollback scripts.

Both language projects use the `sqlite3` CLI (3.35+) as the database engine to keep the exercise
self-contained. SQL dialect details are SQLite, but the expand/backfill/contract and rollback
discipline is the point.

## Starter layout (same in `go/` and `typescript/`)

```
seed.sql                       # provided legacy schema + edge-case rows (do not edit)
migrations/001_expand.sql      # starter: naive rename, no dual-write support
migrations/002_backfill.sql    # starter: trims only
migrations/003_contract.sql    # starter: no-op
rollbacks/001_expand_down.sql
rollbacks/002_backfill_down.sql
rollbacks/003_contract_down.sql
verify.sql                     # starter: trivial query
```

Tests apply `seed.sql` and then your SQL files with `sqlite3 -bail`.

```sh
# Go
cd go && go test ./...

# TypeScript (Node 22+, sqlite3 on PATH)
cd typescript && npm test
```

All starter tests fail; a correct implementation makes them pass.

## Required migration behavior

### 1. `migrations/001_expand.sql` — expand (online, no table rebuild)

- Adds a **nullable** `display_name VARCHAR(200)` column to `customers` (SQLite appends it at the
  end; the expanded column order is not significant).
- Keeps the legacy `full_name TEXT NOT NULL` column and all existing rows untouched
  (`display_name` is `NULL` for pre-existing rows until backfill).
- Installs triggers so old and new code can coexist:
  - **Legacy INSERT** that omits `display_name` fills it immediately using the normalization rule
    below.
  - **Legacy UPDATE of `full_name`** re-derives `display_name` from the new `full_name`.
  - **New UPDATE of `display_name`** mirrors the new value back into `full_name` (old readers keep
    working). New inserts dual-write both columns.
- New writers do not write blank display names.

Normalization rule:
1. `trim(full_name)` if the trimmed value is non-empty.
2. Otherwise the lowercase email local part (text before the first `@`), e.g.
   `Quiet.Fallback+Tag@Example.com` → `quiet.fallback+tag`.
3. If no usable local part exists, `customer-<id>`.

### 2. `migrations/002_backfill.sql` — backfill

- Populates `display_name` for every legacy row where it is missing/blank using the normalization
  rule, without overwriting a valid value written by new code.
- Preserves inner whitespace, case, and Unicode; only surrounding whitespace is trimmed.
- Safe to run after 001; does not drop the compatibility triggers.

### 3. `migrations/003_contract.sql` — contract (brief blocking swap)

- Drops the temporary triggers.
- Replaces the table with the final schema, preserving rows, IDs, `created_at`, uniqueness of
  `email`, and autoincrement behavior for future inserts:
  - `id INTEGER PRIMARY KEY AUTOINCREMENT`
  - `display_name VARCHAR(200) NOT NULL` with a `CHECK` rejecting blank (trimmed empty) or
    length > 200 values
  - `email TEXT NOT NULL UNIQUE`
  - `created_at TEXT NOT NULL`
- `full_name` no longer exists. Inserts using only `display_name` work.

### 4. Rollbacks

- `rollbacks/003_contract_down.sql`: restores the expanded schema (both `full_name TEXT NOT NULL`
  and nullable `display_name`, plus `id`, `created_at`, and unique `email`) filled with the current
  `display_name` values in both name columns, and reinstalls the 001 compatibility triggers so both
  old and new code work again. Normalized values remain (original whitespace/blank raw names are
  not recoverable). Column order in the expanded schema is not significant.
- `rollbacks/002_backfill_down.sql`: intentionally a no-op (un-normalizing would lose data).
- `rollbacks/001_expand_down.sql`: valid after 003-down; drops the triggers and the
  `display_name` column, returning to the exact original schema (`id, full_name, email,
  created_at`) with all rows preserved.

### 5. `verify.sql`

A read-only query returning rows of `check_name|failures` (via
`sqlite3 -noheader -separator '|'`) that reports **0 failures** for every check after a valid
backfill/contract. At minimum check for: null/blank names, names longer than 200, names with
untrimmed surrounding whitespace, and duplicate emails.

## Constraints

- Do not edit tests, `seed.sql`, or schema files outside `migrations/`, `rollbacks/`, and
  `verify.sql`.
- Write each migration/rollback as a transaction that can be piped into `sqlite3 -bail`.
- Do not drop or recreate data tables during 001/002 (expand must stay online for legacy writers).
- Tests simulate writes between phases, constraint failures, new inserts after contract, and the
  full rollback path.

## Acceptance criteria

- All tests in `go/` and/or `typescript/` pass.
- Legacy writes during expansion are reflected in `display_name`; new-style updates are reflected
  back into `full_name`.
- Edge-case seed rows produce: `Ada Lovelace`, `Grace Hopper`, `quiet.fallback+tag`, `empty.name`,
  `José Álvarez`, `Katherine   Johnson` after backfill.
- Final table rejects blank, over-length, and duplicate-email rows and accepts display-name-only
  inserts with a greater autoincrement ID.
- Contract rollback restores dual-write behavior and data; expansion rollback restores the exact
  original schema.

Include a short note in your final response describing why 003 is the only phase that needs a
blocking swap and what is intentionally not reversible.
