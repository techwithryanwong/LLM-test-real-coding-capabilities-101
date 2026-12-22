-- Expand: online, backward-compatible. Legacy full_name stays; new column is nullable.
BEGIN IMMEDIATE;

ALTER TABLE customers ADD COLUMN display_name VARCHAR(200);

-- Legacy INSERT omitting display_name (or writing a blank one): derive it immediately.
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

-- Legacy UPDATE of full_name only: re-derive display_name.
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

-- New UPDATE of display_name only: mirror it back so legacy readers see the new value.
CREATE TRIGGER customers_expand_au_new
AFTER UPDATE OF display_name ON customers
FOR EACH ROW
WHEN NEW.display_name IS NOT OLD.display_name
BEGIN
  UPDATE customers SET full_name = NEW.display_name WHERE id = NEW.id;
END;

COMMIT;
