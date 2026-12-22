# Task 03 — Database migrations

**Design:** expand → backfill → contract with compatibility triggers.

**001_expand.sql:** `ALTER TABLE customers ADD COLUMN display_name VARCHAR(200)` (nullable). Three AFTER triggers:
- `customers_expand_insert_fill` (INSERT when display_name IS NULL): fills display_name from the normalization rule — trim if non-empty, else lowercase email local part, else `customer-<id>`.
- `customers_expand_legacy_update` (UPDATE when full_name changed and display_name did NOT change): re-derives display_name from the new full_name.
- `customers_expand_mirror_update` (UPDATE when display_name changed and full_name did NOT change): mirrors the new display_name into full_name.
Pre-existing rows keep display_name = NULL (backfill in 002). No table rebuild.

**002_backfill.sql:** drops the three triggers, runs one `UPDATE ... WHERE display_name IS NULL OR trim(display_name) = ''` with the same normalization CASE, restores the triggers. New-code values are never overwritten. `full_name` is untouched.

**003_contract.sql (the only blocking swap):** drops the temp triggers, rebuilds the table into `customers_final` with `id INTEGER PRIMARY KEY AUTOINCREMENT`, `display_name VARCHAR(200) NOT NULL CHECK (length(trim(display_name)) > 0 AND length(display_name) <= 200)`, `email TEXT NOT NULL UNIQUE`, `created_at TEXT NOT NULL`, copies rows, drops the old table, renames. IDs, created_at, and autoincrement (via sqlite_sequence) are preserved; `full_name` is gone. The expand phase could stay online; only the contract phase needs to swap because the final schema has no `full_name` and has NOT NULL/CHECK constraints.

**Rollbacks:**
- `003_contract_down.sql`: rebuilds the expanded schema (`full_name TEXT NOT NULL`, nullable `display_name VARCHAR(200)`, id, email, created_at) with both columns filled from the current display_name, reinstalls the 001 triggers.
- `002_backfill_down.sql`: intentionally a no-op (un-normalizing would lose data).
- `001_expand_down.sql`: rebuilds the original schema (id, full_name TEXT NOT NULL, email, created_at) — rows preserved (display_name values filled in where missing), drops the temporary triggers.

**verify.sql:** returns `check_name|failures` rows for: null_or_blank_display_name, over_length_display_name (length > 200), untrimmed_display_name (trim(value) <> value), duplicate_email (HAVING COUNT > 1). All 0 after backfill/contract.

**Not reversible by design:** the original raw (whitespace/blank) full_name values are destroyed by the first backfill; only normalized display_name survives the rollbacks.

**Verification:** all 4 Go and 4 TS migration tests pass (expand dual-writes, backfill normalization incl. seed edge rows, contract constraints/inserts/autoincrement, full rollback path).
