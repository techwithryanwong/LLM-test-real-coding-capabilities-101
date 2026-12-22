-- Roll back expansion after 003_contract_down has restored the expanded schema.
BEGIN IMMEDIATE;

DROP TRIGGER IF EXISTS customers_expand_ai;
DROP TRIGGER IF EXISTS customers_expand_au_old;
DROP TRIGGER IF EXISTS customers_expand_au_new;
ALTER TABLE customers DROP COLUMN display_name;

COMMIT;
