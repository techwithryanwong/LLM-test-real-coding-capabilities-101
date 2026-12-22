-- Contract: brief blocking swap. Drop compatibility triggers, rebuild with final constraints.
BEGIN IMMEDIATE;

DROP TRIGGER IF EXISTS customers_expand_ai;
DROP TRIGGER IF EXISTS customers_expand_au_old;
DROP TRIGGER IF EXISTS customers_expand_au_new;
DROP TABLE IF EXISTS customers_contract;

CREATE TABLE customers_contract (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  display_name VARCHAR(200) NOT NULL
    CHECK (length(trim(display_name)) BETWEEN 1 AND 200),
  email TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);

INSERT INTO customers_contract (id, display_name, email, created_at)
SELECT id, display_name, email, created_at
FROM customers;

DROP TABLE customers;
ALTER TABLE customers_contract RENAME TO customers;

COMMIT;
