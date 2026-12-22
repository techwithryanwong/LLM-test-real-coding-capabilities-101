-- Roll back contract to the expanded (dual-write compatible) schema.
-- Normalized values are preserved in both name columns; raw trimmed whitespace is not restored.
BEGIN IMMEDIATE;

DROP TRIGGER IF EXISTS customers_expand_ai;
DROP TRIGGER IF EXISTS customers_expand_au_old;
DROP TRIGGER IF EXISTS customers_expand_au_new;
DROP TABLE IF EXISTS customers_precontract;

CREATE TABLE customers_precontract (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name TEXT NOT NULL,
  display_name VARCHAR(200),
  email TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);

INSERT INTO customers_precontract (id, full_name, display_name, email, created_at)
SELECT id, display_name, display_name, email, created_at
FROM customers;

DROP TABLE customers;
ALTER TABLE customers_precontract RENAME TO customers;

CREATE TRIGGER customers_expand_ai
AFTER INSERT ON customers
FOR EACH ROW
WHEN NEW.display_name IS NULL OR trim(NEW.display_name) = ''
BEGIN
  UPDATE customers
  SET display_name = COALESCE(
    NULLIF(trim(NEW.full_name), ''),
    CASE
      WHEN instr(NEW.email, '@') > 1
        THEN lower(substr(NEW.email, 1, instr(NEW.email, '@') - 1))
      ELSE 'customer-' || NEW.id
    END
  )
  WHERE id = NEW.id;
END;

CREATE TRIGGER customers_expand_au_old
AFTER UPDATE OF full_name ON customers
FOR EACH ROW
WHEN NEW.full_name IS NOT OLD.full_name AND NEW.display_name IS OLD.display_name
BEGIN
  UPDATE customers
  SET display_name = COALESCE(
    NULLIF(trim(NEW.full_name), ''),
    CASE
      WHEN instr(NEW.email, '@') > 1
        THEN lower(substr(NEW.email, 1, instr(NEW.email, '@') - 1))
      ELSE 'customer-' || NEW.id
    END
  )
  WHERE id = NEW.id;
END;

CREATE TRIGGER customers_expand_au_new
AFTER UPDATE OF display_name ON customers
FOR EACH ROW
WHEN NEW.display_name IS NOT OLD.display_name
BEGIN
  UPDATE customers SET full_name = NEW.display_name WHERE id = NEW.id;
END;

COMMIT;
