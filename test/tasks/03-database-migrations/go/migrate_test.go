package migration_test

import (
	"bytes"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

type harness struct {
	t  *testing.T
	db string
}

func newHarness(t *testing.T, files ...string) *harness {
	t.Helper()
	if _, err := exec.LookPath("sqlite3"); err != nil {
		t.Fatalf("sqlite3 CLI is required: %v", err)
	}
	h := &harness{t: t, db: filepath.Join(t.TempDir(), "customers.db")}
	h.runFile("seed.sql")
	for _, f := range files {
		h.runFile(f)
	}
	return h
}

func (h *harness) runFile(rel string) string {
	h.t.Helper()
	data, err := os.ReadFile(rel)
	if err != nil {
		h.t.Fatalf("read %s: %v", rel, err)
	}
	cmd := exec.Command("sqlite3", "-bail", "-batch", "-noheader", h.db)
	cmd.Stdin = bytes.NewReader(data)
	out, err := cmd.CombinedOutput()
	if err != nil {
		h.t.Fatalf("sqlite3 failed on %s: %v\n%s", rel, err, out)
	}
	return strings.TrimSpace(string(out))
}

func (h *harness) query(sql string) string {
	h.t.Helper()
	cmd := exec.Command("sqlite3", "-bail", "-batch", "-noheader", "-separator", "|", h.db, sql)
	out, err := cmd.CombinedOutput()
	if err != nil {
		h.t.Fatalf("query failed: %v\nsql: %s\n%s", err, sql, out)
	}
	return strings.TrimSpace(string(out))
}

func (h *harness) trySQL(sql string) error {
	cmd := exec.Command("sqlite3", "-bail", "-batch", "-noheader", h.db, sql)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("%v: %s", err, out)
	}
	return nil
}

func (h *harness) mustSQL(sql string) {
	h.t.Helper()
	if err := h.trySQL(sql); err != nil {
		h.t.Fatalf("SQL failed: %v\nsql: %s", err, sql)
	}
}

func (h *harness) expectFail(name, sql string) {
	h.t.Helper()
	if err := h.trySQL(sql); err == nil {
		h.t.Fatalf("%s: expected SQL to fail, but it succeeded: %s", name, sql)
	}
}

func (h *harness) columns() string {
	return strings.ReplaceAll(h.query("SELECT name FROM pragma_table_info('customers') ORDER BY cid"), "\n", ",")
}

func (h *harness) sortedColumns() string {
	return strings.ReplaceAll(h.query("SELECT name FROM pragma_table_info('customers') ORDER BY name"), "\n", ",")
}

func (h *harness) columnInfo(col string) string {
	return h.query(fmt.Sprintf(`SELECT type||'|'||"notnull"||'|'||pk FROM pragma_table_info('customers') WHERE name='%s'`, col))
}

func (h *harness) triggerCount() string {
	return h.query("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND tbl_name='customers'")
}

func (h *harness) verify() map[string]int {
	h.t.Helper()
	out := h.runFile("verify.sql")
	checks := map[string]int{}
	for _, line := range strings.Split(out, "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		parts := strings.Split(line, "|")
		if len(parts) != 2 {
			h.t.Fatalf("verify.sql must return check_name|failures rows, got %q", line)
		}
		n, err := strconv.Atoi(parts[1])
		if err != nil {
			h.t.Fatalf("verify.sql failures column is not an integer: %q", line)
		}
		checks[parts[0]] = n
	}
	if len(checks) < 4 {
		h.t.Fatalf("verify.sql should report at least 4 integrity checks, got %d: %v", len(checks), checks)
	}
	return checks
}

func assertVerifyClean(t *testing.T, h *harness) {
	t.Helper()
	for name, failures := range h.verify() {
		if failures != 0 {
			t.Errorf("verify.sql check %q reported %d failures, want 0", name, failures)
		}
	}
}

func TestExpandSupportsLegacyWritersAndDualWrites(t *testing.T) {
	h := newHarness(t, "migrations/001_expand.sql")

	if got := h.sortedColumns(); got != "created_at,display_name,email,full_name,id" {
		t.Fatalf("columns after expand = %s", got)
	}
	if info := h.columnInfo("display_name"); info != "VARCHAR(200)|0|0" {
		t.Fatalf("display_name must be nullable VARCHAR(200) during expand, got %s", info)
	}
	if got := h.query("SELECT COUNT(*) FROM customers WHERE display_name IS NULL"); got != "6" {
		t.Fatalf("pre-existing rows should remain untouched before backfill, NULL count = %s", got)
	}

	// Legacy insert omitting display_name.
	h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('  Old Writer  ','old.writer@example.com','2025-01-01T00:00:00Z')")
	if got := h.query("SELECT display_name FROM customers WHERE email='old.writer@example.com'"); got != "Old Writer" {
		t.Fatalf("legacy insert display_name = %q, want %q", got, "Old Writer")
	}

	// Legacy insert with whitespace-only name falls back to lowercase local part.
	h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('   ','Fallback.User@Example.com','2025-01-02T00:00:00Z')")
	if got := h.query("SELECT display_name FROM customers WHERE email='Fallback.User@Example.com'"); got != "fallback.user" {
		t.Fatalf("fallback display_name = %q, want fallback.user", got)
	}

	// Legacy update of full_name re-derives display_name.
	h.mustSQL("UPDATE customers SET full_name='  Ada Byron  ' WHERE id=1")
	if got := h.query("SELECT display_name FROM customers WHERE id=1"); got != "Ada Byron" {
		t.Fatalf("legacy update did not re-derive display_name: %q", got)
	}

	// New update of display_name mirrors back into full_name for old readers.
	h.mustSQL("UPDATE customers SET display_name='Grace Murray Hopper' WHERE id=2")
	if got := h.query("SELECT full_name FROM customers WHERE id=2"); got != "Grace Murray Hopper" {
		t.Fatalf("new-style update did not mirror full_name: %q", got)
	}

	// Dual-writing new code keeps its chosen display_name.
	h.mustSQL("INSERT INTO customers (full_name,display_name,email,created_at) VALUES ('Preferred Name','Preferred Name','dual@example.com','2025-01-03T00:00:00Z')")
	if got := h.query("SELECT full_name||'|'||display_name FROM customers WHERE email='dual@example.com'"); got != "Preferred Name|Preferred Name" {
		t.Fatalf("dual-write row = %q", got)
	}

	// A legacy update must not clobber an explicit display name unless full_name changes.
	before := h.query("SELECT display_name FROM customers WHERE email='dual@example.com'")
	h.mustSQL("UPDATE customers SET email='dual2@example.com' WHERE email='dual@example.com'")
	if after := h.query("SELECT display_name FROM customers WHERE email='dual2@example.com'"); after != before {
		t.Fatalf("unrelated email update changed display_name from %q to %q", before, after)
	}
}

func TestBackfillNormalizesDataAndVerifyPasses(t *testing.T) {
	h := newHarness(t, "migrations/001_expand.sql")
	// New code writes a valid display name before backfill: backfill must not overwrite it.
	h.mustSQL("INSERT INTO customers (full_name,display_name,email,created_at) VALUES ('Legacy Raw','Preferred Name','preferred@example.com','2025-02-01T00:00:00Z')")
	h.runFile("migrations/002_backfill.sql")

	want := map[int]string{
		1: "Ada Lovelace",
		2: "Grace Hopper",
		3: "quiet.fallback+tag",
		4: "empty.name",
		5: "José Álvarez",
		6: "Katherine   Johnson",
	}
	for id, expected := range want {
		if got := h.query(fmt.Sprintf("SELECT display_name FROM customers WHERE id=%d", id)); got != expected {
			t.Errorf("id %d display_name = %q, want %q", id, got, expected)
		}
	}
	if got := h.query("SELECT display_name FROM customers WHERE email='preferred@example.com'"); got != "Preferred Name" {
		t.Errorf("backfill overwrote new-code display_name: %q", got)
	}
	if got := h.query("SELECT COUNT(*) FROM customers WHERE full_name IS NULL OR display_name IS NULL"); got != "0" {
		t.Errorf("backfill left null names: %s", got)
	}
	assertVerifyClean(t, h)

	// Compatibility triggers still work after backfill.
	h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('  After Backfill  ','after.backfill@example.com','2025-02-02T00:00:00Z')")
	if got := h.query("SELECT display_name FROM customers WHERE email='after.backfill@example.com'"); got != "After Backfill" {
		t.Errorf("insert after backfill did not populate display_name: %q", got)
	}
}

func TestContractFinalSchemaConstraintsAndInserts(t *testing.T) {
	h := newHarness(t, "migrations/001_expand.sql", "migrations/002_backfill.sql", "migrations/003_contract.sql")

	if got := h.columns(); got != "id,display_name,email,created_at" {
		t.Fatalf("final columns = %s, want id,display_name,email,created_at", got)
	}
	if info := h.columnInfo("id"); info != "INTEGER|0|1" {
		t.Fatalf("id column info = %s", info)
	}
	if info := h.columnInfo("display_name"); info != "VARCHAR(200)|1|0" {
		t.Fatalf("display_name column info = %s", info)
	}
	if info := h.columnInfo("email"); info != "TEXT|1|0" {
		t.Fatalf("email column info = %s", info)
	}
	if info := h.columnInfo("created_at"); info != "TEXT|1|0" {
		t.Fatalf("created_at column info = %s", info)
	}
	if got := h.triggerCount(); got != "0" {
		t.Fatalf("temporary triggers must be dropped in contract, found %s", got)
	}
	if got := h.query("SELECT COUNT(*) FROM customers"); got != "6" {
		t.Fatalf("row count after contract = %s, want 6", got)
	}
	if got := h.query("SELECT display_name FROM customers WHERE id=3"); got != "quiet.fallback+tag" {
		t.Fatalf("data not preserved through contract: %q", got)
	}
	assertVerifyClean(t, h)

	// Display-name-only insert works and continues AUTOINCREMENT after max seeded id.
	h.mustSQL("INSERT INTO customers (display_name,email,created_at) VALUES ('New Customer','new@example.com','2025-03-01T00:00:00Z')")
	if got := h.query("SELECT id||'|'||display_name FROM customers WHERE email='new@example.com'"); got != "7|New Customer" {
		t.Fatalf("post-contract insert = %q, want 7|New Customer", got)
	}

	// Final constraints reject bad rows.
	h.expectFail("blank display_name", "INSERT INTO customers (display_name,email,created_at) VALUES ('   ','blank@example.com','2025-03-01T00:00:00Z')")
	h.expectFail("empty display_name", "INSERT INTO customers (display_name,email,created_at) VALUES ('','empty@example.com','2025-03-01T00:00:00Z')")
	h.expectFail("null display_name", "INSERT INTO customers (display_name,email,created_at) VALUES (NULL,'null@example.com','2025-03-01T00:00:00Z')")
	longName := strings.Repeat("a", 201)
	h.expectFail("201-char display_name", fmt.Sprintf("INSERT INTO customers (display_name,email,created_at) VALUES ('%s','long@example.com','2025-03-01T00:00:00Z')", longName))
	h.expectFail("duplicate email", "INSERT INTO customers (display_name,email,created_at) VALUES ('Other','new@example.com','2025-03-01T00:00:00Z')")
	h.expectFail("legacy full_name column", "INSERT INTO customers (full_name,email,created_at) VALUES ('Legacy','legacy@example.com','2025-03-01T00:00:00Z')")

	// Boundary length 200 is accepted.
	name200 := strings.Repeat("b", 200)
	h.mustSQL(fmt.Sprintf("INSERT INTO customers (display_name,email,created_at) VALUES ('%s','limit@example.com','2025-03-01T00:00:00Z')", name200))
	if got := h.query("SELECT length(display_name) FROM customers WHERE email='limit@example.com'"); got != "200" {
		t.Fatalf("200-char name length = %s", got)
	}
}

func TestFullRollbackPreservesRowsAndRestoresBehavior(t *testing.T) {
	h := newHarness(t, "migrations/001_expand.sql", "migrations/002_backfill.sql", "migrations/003_contract.sql")
	h.mustSQL("INSERT INTO customers (display_name,email,created_at) VALUES ('New After Contract','new.after@example.com','2025-04-01T00:00:00Z')")

	h.runFile("rollbacks/003_contract_down.sql")
	if got := h.sortedColumns(); got != "created_at,display_name,email,full_name,id" {
		t.Fatalf("columns after contract rollback = %s", got)
	}
	if info := h.columnInfo("full_name"); info != "TEXT|1|0" {
		t.Fatalf("full_name info after contract rollback = %s", info)
	}
	if info := h.columnInfo("display_name"); info != "VARCHAR(200)|0|0" {
		t.Fatalf("display_name info after contract rollback = %s", info)
	}
	if got := h.query("SELECT COUNT(*) FROM customers WHERE full_name IS NOT NULL AND display_name IS NOT NULL"); got != "7" {
		t.Fatalf("rows with both name columns after contract rollback = %s, want 7", got)
	}
	if got := h.query("SELECT full_name||'|'||display_name FROM customers WHERE id=7"); got != "New After Contract|New After Contract" {
		t.Fatalf("post-contract row after rollback = %q", got)
	}

	// Expanded behavior is back: old inserts and new updates both work.
	h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('  Rolled Back  ','rolled.back@example.com','2025-04-02T00:00:00Z')")
	if got := h.query("SELECT display_name FROM customers WHERE email='rolled.back@example.com'"); got != "Rolled Back" {
		t.Fatalf("old-style insert after contract rollback = %q", got)
	}
	h.mustSQL("UPDATE customers SET display_name='Renamed New' WHERE id=7")
	if got := h.query("SELECT full_name FROM customers WHERE id=7"); got != "Renamed New" {
		t.Fatalf("new-style update after contract rollback mirrored full_name = %q", got)
	}

	h.runFile("rollbacks/002_backfill_down.sql")
	if got := h.query("SELECT COUNT(*) FROM customers"); got != "8" {
		t.Fatalf("backfill rollback should be a data-preserving no-op, count = %s", got)
	}

	h.runFile("rollbacks/001_expand_down.sql")
	if got := h.columns(); got != "id,full_name,email,created_at" {
		t.Fatalf("columns after expand rollback = %s", got)
	}
	if info := h.columnInfo("full_name"); info != "TEXT|1|0" {
		t.Fatalf("full_name info after expand rollback = %s", info)
	}
	if got := h.triggerCount(); got != "0" {
		t.Fatalf("triggers remain after expand rollback: %s", got)
	}
	if got := h.query("SELECT COUNT(*) FROM customers"); got != "8" {
		t.Fatalf("row count after expand rollback = %s, want 8", got)
	}
	if got := h.query("SELECT full_name FROM customers WHERE id=7"); got != "Renamed New" {
		t.Fatalf("normalized data lost on expand rollback: %q", got)
	}
	if got := h.query("SELECT full_name FROM customers WHERE id=3"); got != "quiet.fallback+tag" {
		t.Fatalf("fallback data lost on expand rollback: %q", got)
	}
	h.mustSQL("INSERT INTO customers (full_name,email,created_at) VALUES ('Original Schema','original@example.com','2025-04-03T00:00:00Z')")
	if got := h.query("SELECT COUNT(*) FROM customers"); got != "9" {
		t.Fatalf("original-schema insert failed, count = %s", got)
	}
}
