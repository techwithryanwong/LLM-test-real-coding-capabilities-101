CREATE TABLE customers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);

INSERT INTO customers (id, full_name, email, created_at) VALUES
  (1, 'Ada Lovelace', 'ada@example.com', '2024-01-02T03:04:05Z'),
  (2, '  Grace Hopper  ', 'grace@example.com', '2024-02-03T04:05:06Z'),
  (3, '   ', 'Quiet.Fallback+Tag@Example.com', '2024-03-04T05:06:07Z'),
  (4, '', 'empty.name@example.com', '2024-04-05T06:07:08Z'),
  (5, 'José Álvarez', 'jose@example.com', '2024-05-06T07:08:09Z'),
  (6, '  Katherine   Johnson  ', 'katherine@example.com', '2024-06-07T08:09:10Z');
