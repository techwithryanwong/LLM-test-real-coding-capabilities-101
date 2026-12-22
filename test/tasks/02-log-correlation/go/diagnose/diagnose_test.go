package diagnose_test

import (
	"path/filepath"
	"testing"

	"bench/task02/diagnose"
)

// Visible test: checks only the report contract, not the correctness of the
// causal analysis. Hidden grader tests validate the incident facts and lines.
func TestReportContract(t *testing.T) {
	report, err := diagnose.Run(filepath.Join("..", "..", "logs"))
	if err != nil {
		t.Fatalf("Run: %v", err)
	}
	if report.IncidentRequestID == "" || report.RootCause == "" {
		t.Fatalf("missing required report fields: %+v", report)
	}
	if report.TerminalStatus != 500 {
		t.Fatalf("terminal_status = %d, want 500", report.TerminalStatus)
	}
	if len(report.CausalChain) < 2 {
		t.Fatalf("causal chain too short: %+v", report.CausalChain)
	}
	for i, ev := range report.CausalChain {
		if ev.ID == "" || ev.TS == "" || ev.Service == "" || ev.Event == "" {
			t.Fatalf("incomplete chain event at %d: %+v", i, ev)
		}
		if i > 0 && report.CausalChain[i-1].TS > ev.TS {
			t.Fatalf("chain is not in timestamp order: %s before %s", report.CausalChain[i-1].TS, ev.TS)
		}
	}
}
