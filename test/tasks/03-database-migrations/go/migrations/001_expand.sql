-- Starter: naive rename. Breaks legacy writers and skips expansion safeguards.
BEGIN IMMEDIATE;
ALTER TABLE customers RENAME COLUMN full_name TO display_name;
COMMIT;
