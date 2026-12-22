# Answer key — Task 03: Database Migration with Rollback

## Reference solution

Overlay `solution/go/` or `solution/typescript/` (identical SQL files) onto the corresponding
starter:

| File | Purpose |
| --- | --- |
| `migrations/001_expand.sql` | `ALTER TABLE ... ADD COLUMN display_name VARCHAR(200)` (nullable, online) + three triggers: insert fills display name using normalization; legacy `full_name` update re-derives `display_name`; new `display_name` update mirrors `full_name` for old readers. |
| `migrations/002_backfill.sql` | One `UPDATE ... WHERE display_name IS NULL OR trim(display_name) = ''` using `COALESCE(NULLIF(trim(full_name),''), lower(local-part), 'customer-'||id)`. Does not overwrite valid new-code values. Compatibility triggers remain active, so `full_name` also mirrors the backfilled name. |
| `migrations/003_contract.sql` | Drops the three triggers, rebuilds `customers` with `display_name VARCHAR(200) NOT NULL CHECK (length(trim(display_name)) BETWEEN 1 AND 200)`, `email UNIQUE NOT NULL`, preserves IDs and AUTOINCREMENT. |
| `rollbacks/003_contract_down.sql` | Rebuilds the expanded table with `full_name` and nullable `display_name` (both populated from current `display_name`) and recreates the three compatibility triggers. |
| `rollbacks/002_backfill_down.sql` | Intentional data-preserving no-op: un-normalizing would lose data. |
| `rollbacks/001_expand_down.sql` | Drops triggers and `ALTER TABLE ... DROP COLUMN display_name`, restoring the exact original 4-column schema. Valid after 003-down. |
| `verify.sql` | Four `check_name|failures` rows: null/blank, length > 200, untrimmed, duplicate email. All zero on valid states. |

## Expected edge-case backfill values

| id | legacy `full_name` | backfilled `display_name` |
| --- | --- | --- |
| 1 | `Ada Lovelace` | `Ada Lovelace` |
| 2 | `  Grace Hopper  ` | `Grace Hopper` |
| 3 | `   ` | `quiet.fallback+tag` |
| 4 | `` | `empty.name` |
| 5 | `José Álvarez` | `José Álvarez` |
| 6 | `  Katherine   Johnson  ` | `Katherine   Johnson` |

## Why only 003 blocks / what is not reversible

- 001 only adds a nullable column and triggers; row updates stay normal DML. 002 is one set-based
  `UPDATE` that can be batched in production. 003 must swap the physical table and install the
  final `NOT NULL`/`CHECK` constraints, which requires a brief write lock/pause (in PostgreSQL:
  `ACCESS EXCLUSIVE` swap; in SQLite: write transaction).
- Trimming whitespace and replacing blank legacy names with email-local-part fallbacks is
  intentionally not reversible: the original raw blank/whitespace values are not retained.
  Rolling back 003 restores the normalized data and dual-write compatibility, not raw whitespace.

## Verification performed

- Starter: Go 4/4 tests fail; TypeScript 4/4 tests fail.
- Reference overlay: `go test ./...` → `ok bench/task03`; `npm test` → 4 pass, 0 fail.
- Manual SQL checks inside tests cover trigger behavior between phases, idempotent no-op rollback,
  final constraints, AUTOINCREMENT continuation, and full rollback to legacy schema.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Expand phase is online (no rename/drop of `full_name`), adds nullable column, supports legacy inserts/updates and new-style updates via triggers. |
| 1 | Backfill normalizes correctly, derives email-local-part fallbacks, preserves Unicode/inner whitespace, and does not clobber new-code names. |
| 1 | Contract produces exact final schema/constraints, drops triggers, preserves rows/IDs/uniqueness/autoincrement, and verify.sql reports zero failures for at least 4 meaningful checks. |
| 1 | Rollback path 003-down → 002-down → 001-down works in order, restores dual-write behavior, preserves data, and ends in the exact original schema. |

Award 0 of 4 if the candidate drops/recreates data in 001, truncates over-length names silently,
edits tests/seed, or leaves rollback scripts as stubs.
