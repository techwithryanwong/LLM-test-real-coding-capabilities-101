-- Starter: trims surrounding whitespace but does not derive fallbacks.
BEGIN IMMEDIATE;
UPDATE customers SET display_name = trim(display_name);
COMMIT;
