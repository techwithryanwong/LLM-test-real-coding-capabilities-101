-- 002 backfill is intentionally irreversible:
-- trimming and fallback names lose the original blank/whitespace raw values.
-- Keep this file as a data-preserving no-op so rollback runners can step through it.
SELECT 1 WHERE 0;
