// Package diagnose reconstructs the causal chain for the failed request.
package diagnose

import (
	"bufio"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

type ChainEvent struct {
	ID      string `json:"id"`
	TS      string `json:"ts"`
	Service string `json:"service"`
	Event   string `json:"event"`
}

type Report struct {
	IncidentRequestID   string       `json:"incident_request_id"`
	TerminalStatus      int          `json:"terminal_status"`
	BlockingTransaction string       `json:"blocking_transaction"`
	FailedTransaction   string       `json:"failed_transaction"`
	RootCause           string       `json:"root_cause"`
	CausalChain         []ChainEvent `json:"causal_chain"`
}

type logLine struct {
	ID        string `json:"id"`
	TS        string `json:"ts"`
	Service   string `json:"service"`
	Level     string `json:"level"`
	Msg       string `json:"msg"`
	RequestID string `json:"request_id"`
	Tx        string `json:"tx"`
	BlockerTx string `json:"blocker_tx"`
	Status    int    `json:"status"`
}

func readLogs(path string) ([]logLine, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var out []logLine
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 0, 64*1024), 1024*1024)
	for sc.Scan() {
		line := strings.TrimSpace(sc.Text())
		if line == "" {
			continue
		}
		var l logLine
		if err := json.Unmarshal([]byte(line), &l); err != nil {
			return nil, err
		}
		out = append(out, l)
	}
	return out, sc.Err()
}

func event(l logLine) ChainEvent {
	return ChainEvent{ID: l.ID, TS: l.TS, Service: l.Service, Event: l.Msg}
}

// Run reads the three log files and returns the incident report.
//
// Starter implementation: it only links the web and app 500 lines for the
// failed request. It does not follow the failed transaction into the database
// or investigate which transaction held the lock.
func Run(logDir string) (Report, error) {
	var all []logLine
	for _, svc := range []string{"web", "app", "db"} {
		lines, err := readLogs(filepath.Join(logDir, svc+".jsonl"))
		if err != nil {
			return Report{}, err
		}
		all = append(all, lines...)
	}

	var webErr *logLine
	for i := range all {
		l := all[i]
		if l.Service == "web" && l.Status == 500 && l.RequestID != "" {
			webErr = &all[i]
			break
		}
	}
	if webErr == nil {
		return Report{}, errors.New("no failed web request found")
	}
	chain := []ChainEvent{event(*webErr)}
	for _, l := range all {
		if l.Service == "app" && l.RequestID == webErr.RequestID && l.Status == 500 {
			chain = append(chain, event(l))
		}
	}
	sort.SliceStable(chain, func(i, j int) bool { return chain[i].TS < chain[j].TS })
	return Report{
		IncidentRequestID: webErr.RequestID,
		TerminalStatus:    500,
		RootCause:         "The application returned HTTP 500 after the web tier forwarded the request.",
		CausalChain:       chain,
	}, nil
}
