import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

class Harness {
  readonly db: string;

  constructor(files: string[]) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'task03-'));
    this.db = path.join(dir, 'customers.db');
    this.runFile('seed.sql');
    for (const file of files) this.runFile(file);
  }

  runFile(rel: string): string {
    const input = fs.readFileSync(path.resolve(rel), 'utf8');
    return execFileSync('sqlite3', ['-bail', '-batch', '-noheader', this.db], { input, encoding: 'utf8' }).trim();
  }

  query(sql: string): string {
    return execFileSync('sqlite3', ['-bail', '-batch', '-noheader', '-separator', '|', this.db, sql], {
      encoding: 'utf8',
    }).trim();
  }

  mustSQL(sql: string): void {
    this.query(sql);
  }

  expectFail(name: string, sql: string): void {
    assert.throws(() => this.query(sql), `${name}: expected SQL to fail: ${sql}`);
  }

  columns(): string {
    return this.query("SELECT name FROM pragma_table_info('customers') ORDER BY cid").split('\n').join(',');
  }

  sortedColumns(): string {
    return this.query("SELECT name FROM pragma_table_info('customers') ORDER BY name").split('\n').join(',');
  }

  columnInfo(col: string): string {
    return this.query(`SELECT type||'|'||"notnull"||'|'||pk FROM pragma_table_info('customers') WHERE name='${col}'`);
  }

  triggerCount(): string {
    return this.query("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND tbl_name='customers'");
  }

  verify(): Record<string, number> {
    const out = this.runFile('verify.sql');
    const checks: Record<string, number> = {};
    for (const raw of out.split('\n')) {
      const line = raw.trim();
      if (!line) continue;
      const parts = line.split('|');
      assert.equal(parts.length, 2, `verify.sql must return check_name|failures rows, got ${JSON.stringify(line)}`);
      const failures = Number(parts[1]);
      assert.ok(Number.isInteger(failures), `verify.sql failures column is not an integer: ${line}`);
      checks[parts[0]] = failures;
    }
    assert.ok(Object.keys(checks).length >= 4, `verify.sql should report at least 4 integrity checks, got ${JSON.stringify(checks)}`);
    return checks;
  }
}

function assertVerifyClean(h: Harness): void {
  for (const [name, failures] of Object.entries(h.verify())) {
    assert.equal(failures, 0, `verify.sql check ${name} reported ${failures} failures`);
  }
}

test('expand supports legacy writers and dual writes', () => {
  const h = new Harness(['migrations/001_expand.sql']);
  assert.equal(h.sortedColumns(), 'created_at,display_name,email,full_name,id');
  assert.equal(h.columnInfo('display_name'), 'VARCHAR(200)|0|0', 'display_name must be nullable VARCHAR(200) during expand');
  assert.equal(h.query('SELECT COUNT(*) FROM customers WHERE display_name IS NULL'), '6', 'pre-existing rows remain untouched before backfill');

  h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('  Old Writer  ','old.writer@example.com','2025-01-01T00:00:00Z')");
  assert.equal(h.query("SELECT display_name FROM customers WHERE email='old.writer@example.com'"), 'Old Writer');

  h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('   ','Fallback.User@Example.com','2025-01-02T00:00:00Z')");
  assert.equal(h.query("SELECT display_name FROM customers WHERE email='Fallback.User@Example.com'"), 'fallback.user');

  h.mustSQL("UPDATE customers SET full_name='  Ada Byron  ' WHERE id=1");
  assert.equal(h.query('SELECT display_name FROM customers WHERE id=1'), 'Ada Byron');

  h.mustSQL("UPDATE customers SET display_name='Grace Murray Hopper' WHERE id=2");
  assert.equal(h.query('SELECT full_name FROM customers WHERE id=2'), 'Grace Murray Hopper');

  h.mustSQL("INSERT INTO customers (full_name,display_name,email,created_at) VALUES ('Preferred Name','Preferred Name','dual@example.com','2025-01-03T00:00:00Z')");
  assert.equal(h.query("SELECT full_name||'|'||display_name FROM customers WHERE email='dual@example.com'"), 'Preferred Name|Preferred Name');

  const before = h.query("SELECT display_name FROM customers WHERE email='dual@example.com'");
  h.mustSQL("UPDATE customers SET email='dual2@example.com' WHERE email='dual@example.com'");
  assert.equal(h.query("SELECT display_name FROM customers WHERE email='dual2@example.com'"), before);
});

test('backfill normalizes data and verify passes', () => {
  const h = new Harness(['migrations/001_expand.sql']);
  h.mustSQL("INSERT INTO customers (full_name,display_name,email,created_at) VALUES ('Legacy Raw','Preferred Name','preferred@example.com','2025-02-01T00:00:00Z')");
  h.runFile('migrations/002_backfill.sql');

  const want: Record<number, string> = {
    1: 'Ada Lovelace',
    2: 'Grace Hopper',
    3: 'quiet.fallback+tag',
    4: 'empty.name',
    5: 'José Álvarez',
    6: 'Katherine   Johnson',
  };
  for (const [id, expected] of Object.entries(want)) {
    assert.equal(h.query(`SELECT display_name FROM customers WHERE id=${id}`), expected, `id ${id}`);
  }
  assert.equal(h.query("SELECT display_name FROM customers WHERE email='preferred@example.com'"), 'Preferred Name', 'backfill must not overwrite new-code display_name');
  assert.equal(h.query('SELECT COUNT(*) FROM customers WHERE full_name IS NULL OR display_name IS NULL'), '0');
  assertVerifyClean(h);

  h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('  After Backfill  ','after.backfill@example.com','2025-02-02T00:00:00Z')");
  assert.equal(h.query("SELECT display_name FROM customers WHERE email='after.backfill@example.com'"), 'After Backfill');
});

test('contract produces final schema, constraints, and accepts new inserts', () => {
  const h = new Harness(['migrations/001_expand.sql', 'migrations/002_backfill.sql', 'migrations/003_contract.sql']);
  assert.equal(h.columns(), 'id,display_name,email,created_at');
  assert.equal(h.columnInfo('id'), 'INTEGER|0|1');
  assert.equal(h.columnInfo('display_name'), 'VARCHAR(200)|1|0');
  assert.equal(h.columnInfo('email'), 'TEXT|1|0');
  assert.equal(h.columnInfo('created_at'), 'TEXT|1|0');
  assert.equal(h.triggerCount(), '0');
  assert.equal(h.query('SELECT COUNT(*) FROM customers'), '6');
  assert.equal(h.query('SELECT display_name FROM customers WHERE id=3'), 'quiet.fallback+tag');
  assertVerifyClean(h);

  h.mustSQL("INSERT INTO customers (display_name,email,created_at) VALUES ('New Customer','new@example.com','2025-03-01T00:00:00Z')");
  assert.equal(h.query("SELECT id||'|'||display_name FROM customers WHERE email='new@example.com'"), '7|New Customer');

  h.expectFail('blank display_name', "INSERT INTO customers (display_name,email,created_at) VALUES ('   ','blank@example.com','2025-03-01T00:00:00Z')");
  h.expectFail('empty display_name', "INSERT INTO customers (display_name,email,created_at) VALUES ('','empty@example.com','2025-03-01T00:00:00Z')");
  h.expectFail('null display_name', "INSERT INTO customers (display_name,email,created_at) VALUES (NULL,'null@example.com','2025-03-01T00:00:00Z')");
  h.expectFail('201-char display_name', `INSERT INTO customers (display_name,email,created_at) VALUES ('${'a'.repeat(201)}','long@example.com','2025-03-01T00:00:00Z')`);
  h.expectFail('duplicate email', "INSERT INTO customers (display_name,email,created_at) VALUES ('Other','new@example.com','2025-03-01T00:00:00Z')");
  h.expectFail('legacy full_name column', "INSERT INTO customers (full_name,email,created_at) VALUES ('Legacy','legacy@example.com','2025-03-01T00:00:00Z')");

  h.mustSQL(`INSERT INTO customers (display_name,email,created_at) VALUES ('${'b'.repeat(200)}','limit@example.com','2025-03-01T00:00:00Z')`);
  assert.equal(h.query("SELECT length(display_name) FROM customers WHERE email='limit@example.com'"), '200');
});

test('full rollback preserves rows and restores expanded then original behavior', () => {
  const h = new Harness(['migrations/001_expand.sql', 'migrations/002_backfill.sql', 'migrations/003_contract.sql']);
  h.mustSQL("INSERT INTO customers (display_name,email,created_at) VALUES ('New After Contract','new.after@example.com','2025-04-01T00:00:00Z')");

  h.runFile('rollbacks/003_contract_down.sql');
  assert.equal(h.sortedColumns(), 'created_at,display_name,email,full_name,id');
  assert.equal(h.columnInfo('full_name'), 'TEXT|1|0');
  assert.equal(h.columnInfo('display_name'), 'VARCHAR(200)|0|0');
  assert.equal(h.query('SELECT COUNT(*) FROM customers WHERE full_name IS NOT NULL AND display_name IS NOT NULL'), '7');
  assert.equal(h.query('SELECT full_name||\'|\'||display_name FROM customers WHERE id=7'), 'New After Contract|New After Contract');

  h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('  Rolled Back  ','rolled.back@example.com','2025-04-02T00:00:00Z')");
  assert.equal(h.query("SELECT display_name FROM customers WHERE email='rolled.back@example.com'"), 'Rolled Back');
  h.mustSQL("UPDATE customers SET display_name='Renamed New' WHERE id=7");
  assert.equal(h.query('SELECT full_name FROM customers WHERE id=7'), 'Renamed New');

  h.runFile('rollbacks/002_backfill_down.sql');
  assert.equal(h.query('SELECT COUNT(*) FROM customers'), '8', 'backfill rollback should be a data-preserving no-op');

  h.runFile('rollbacks/001_expand_down.sql');
  assert.equal(h.columns(), 'id,full_name,email,created_at');
  assert.equal(h.columnInfo('full_name'), 'TEXT|1|0');
  assert.equal(h.triggerCount(), '0');
  assert.equal(h.query('SELECT COUNT(*) FROM customers'), '8');
  assert.equal(h.query('SELECT full_name FROM customers WHERE id=7'), 'Renamed New');
  assert.equal(h.query('SELECT full_name FROM customers WHERE id=3'), 'quiet.fallback+tag');

  h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('Original Schema','original@example.com','2025-04-03T00:00:00Z')");
  assert.equal(h.query('SELECT COUNT(*) FROM customers'), '9');
});
