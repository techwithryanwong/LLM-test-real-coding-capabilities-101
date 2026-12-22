-- Backfill legacy rows without overwriting valid values already written by new code.
BEGIN IMMEDIATE;

UPDATE customers
SET display_name = COALESCE(
  NULLIF(trim(full_name), ''),
  CASE
    WHEN instr(email, '@') > 1
      THEN lower(substr(email, 1, instr(email, '@') - 1))
    ELSE 'customer-' || id
  END
)
WHERE display_name IS NULL OR trim(display_name) = '';

COMMIT;
