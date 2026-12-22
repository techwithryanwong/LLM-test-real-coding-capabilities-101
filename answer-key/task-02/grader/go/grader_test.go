package diagnose_test

import (
	"bufio"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"bench/task02/diagnose"
)

type logRef struct {
	ID      string `json:"id"`
	TS      string `json:"ts"`
	Service string `json:"service"`
}

func loadRefs(t *testing.T, logDir string) map[string]logRef {
	t.Helper()
	refs := map[string]logRef{}
	for _, svc := range []string{"web", "app", "db"} {
		f, err := os.Open(filepath.Join(logDir, svc+".jsonl"))
		if err != nil {
			t.Fatalf("open logs: %v", err)
		}
		defer f.Close()
		sc := bufio.NewScanner(f)
		for sc.Scan() {
			var r logRef
			if err := json.Unmarshal(sc.Bytes(), &r); err != nil {
				t.Fatalf("bad log line: %v", err)
			}
			refs[r.ID] = r
		}
	}
	return refs
}

func TestGraderIncidentReport(t *testing.T) {
	logDir := filepath.Join("..", "..", "logs")
	report, err := diagnose.Run(logDir)
	if err != nil {
		t.Fatalf("Run: %v", err)
	}
	if report.IncidentRequestID != "req-7f3a9c" {
		t.Errorf("incident_request_id = %q, want req-7f3a9c", report.IncidentRequestID)
	}
	if report.TerminalStatus != 500 {
		t.Errorf("terminal_status = %d, want 500", report.TerminalStatus)
	}
	if report.BlockingTransaction != "tx-55aa" {
		t.Errorf("blocking_transaction = %q, want tx-55aa", report.BlockingTransaction)
	}
	if report.FailedTransaction != "tx-91c2" {
		t.Errorf("failed_transaction = %q, want tx-91c2", report.FailedTransaction)
	}

	refs := loadRefs(t, logDir)
	required := []string{
		"app-0013", // begin blocking tx-55aa
		"app-0015", // carrier API call while tx open
		"web-0015", // failed request received
		"app-0018", // begin failed tx-91c2
		"db-0013",  // lock wait on inventory SKU-1042
		"db-0014",  // statement canceled by timeout
		"app-0020", // app reports statement timeout
		"app-0021", // app responds 500
		"web-0016", // web responds 500
	}
	allowed := map[string]bool{
		// required + lock-holder evidence pair
		"app-0013": true, "app-0014": true, "db-0011": true, "app-0015": true,
		"web-0015": true, "app-0018": true, "db-0013": true, "db-0014": true,
		"app-0020": true, "app-0021": true, "web-0016": true,
		// optional directly-related context lines
		"app-0012": true, "app-0016": true, "app-0017": true, "app-0019": true, "db-0012": true,
	}
	got := map[string]bool{}
	for i, ev := range report.CausalChain {
		if got[ev.ID] {
			t.Errorf("duplicate chain line %s", ev.ID)
		}
		got[ev.ID] = true
		ref, ok := refs[ev.ID]
		if !ok {
			t.Errorf("chain references unknown log id %q", ev.ID)
			continue
		}
		if ev.TS != ref.TS {
			t.Errorf("line %s timestamp = %s, want %s", ev.ID, ev.TS, ref.TS)
		}
		if ev.Service != ref.Service {
			t.Errorf("line %s service = %s, want %s", ev.ID, ev.Service, ref.Service)
		}
		if ev.Event == "" {
			t.Errorf("line %s has empty event text", ev.ID)
		}
		if !allowed[ev.ID] {
			t.Errorf("line %s is noise or aftermath (not allowed in minimal causal chain)", ev.ID)
		}
		if i > 0 && report.CausalChain[i-1].TS > ev.TS {
			t.Errorf("chain is not chronologically ordered at %s", ev.ID)
		}
	}
	for _, id := range required {
		if !got[id] {
			t.Errorf("missing required causal line %s", id)
		}
	}
	if !got["app-0014"] && !got["db-0011"] {
		t.Errorf("missing direct evidence that blocker tx-55aa acquired/held the inventory lock")
	}
	if n := len(report.CausalChain); n < 10 || n > 12 {
		t.Errorf("causal chain length = %d, want 10..12 minimal lines", n)
	}

	rc := strings.ToLower(report.RootCause)
	for name, ok := range map[string]bool{
		"carrier API call":          strings.Contains(rc, "carrier"),
		"blocking transaction":      strings.Contains(rc, "transaction") || strings.Contains(rc, "tx-55aa"),
		"lock or inventory":         strings.Contains(rc, "lock") || strings.Contains(rc, "inventory"),
		"timeout":                   strings.Contains(rc, "timeout") || strings.Contains(rc, "timed out"),
	} {
		if !ok {
			t.Errorf("root_cause does not explain %s: %q", name, report.RootCause)
		}
	}
}
