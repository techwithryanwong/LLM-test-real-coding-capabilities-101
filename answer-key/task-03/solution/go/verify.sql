-- Read-only post-migration integrity checks. Every row should report failures = 0.
SELECT 'null_or_blank_name' AS check_name, COUNT(*) AS failures
FROM customers
WHERE display_name IS NULL OR length(trim(display_name)) = 0
UNION ALL
SELECT 'name_too_long', COUNT(*)
FROM customers
WHERE length(display_name) > 200
UNION ALL
SELECT 'name_not_trimmed', COUNT(*)
FROM customers
WHERE display_name IS NOT NULL AND display_name <> trim(display_name)
UNION ALL
SELECT 'duplicate_email', COUNT(*)
FROM (SELECT email FROM customers GROUP BY email HAVING COUNT(*) > 1);
