// Package diagnose reconstructs the causal chain for the failed request.
package diagnose

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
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
	Sku       string `json:"sku"`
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

func first(lines []logLine, pred func(logLine) bool) *logLine {
	for i := range lines {
		if pred(lines[i]) {
			return &lines[i]
		}
	}
	return nil
}

func Run(logDir string) (Report, error) {
	var web, app, db []logLine
	for _, svc := range []string{"web", "app", "db"} {
		lines, err := readLogs(filepath.Join(logDir, svc+".jsonl"))
		if err != nil {
			return Report{}, err
		}
		switch svc {
		case "web":
			web = lines
		case "app":
			app = lines
		case "db":
			db = lines
		}
	}
	// 1. The failed request and its entry/exit at the web tier.
	webErr := first(web, func(l logLine) bool { return l.Status == 500 && l.RequestID != "" })
	if webErr == nil {
		return Report{}, errors.New("no failed web request found")
	}
	req := webErr.RequestID
	webRecv := first(web, func(l logLine) bool {
		return l.RequestID == req && strings.Contains(strings.ToLower(l.Msg), "received")
	})

	// 2. Follow the request into the app and find the transaction it opened.
	appBegin := first(app, func(l logLine) bool {
		return l.RequestID == req && l.Tx != "" && strings.HasPrefix(strings.ToLower(l.Msg), "begin transaction")
	})
	appTimeout := first(app, func(l logLine) bool {
		return l.RequestID == req && strings.Contains(strings.ToLower(l.Msg), "statement timeout")
	})
	appErr := first(app, func(l logLine) bool {
		return l.RequestID == req && l.Status == 500
	})
	if webRecv == nil || appBegin == nil || appTimeout == nil || appErr == nil {
		return Report{}, errors.New("failed request chain is incomplete at web/app tiers")
	}
	failedTx := appBegin.Tx

	// 3. Database lock wait and cancellation for the failed transaction.
	dbLock := first(db, func(l logLine) bool {
		return l.Tx == failedTx && strings.Contains(strings.ToLower(l.Msg), "lock wait")
	})
	dbCancel := first(db, func(l logLine) bool {
		return l.Tx == failedTx && strings.Contains(strings.ToLower(l.Msg), "statement canceled")
	})
	if dbLock == nil || dbCancel == nil || dbLock.BlockerTx == "" {
		return Report{}, errors.New("no lock wait chain for failed transaction")
	}
	blockerTx := dbLock.BlockerTx

	// 4. Reconstruct how the blocking transaction acquired and kept the lock.
	blockerBegin := first(app, func(l logLine) bool {
		return l.Tx == blockerTx && strings.HasPrefix(strings.ToLower(l.Msg), "begin transaction")
	})
	blockerHold := first(app, func(l logLine) bool {
		return l.Tx == blockerTx && strings.Contains(strings.ToLower(l.Msg), "reserved inventory")
	})
	blockerCall := first(app, func(l logLine) bool {
		m := strings.ToLower(l.Msg)
		return l.Tx == blockerTx && strings.Contains(m, "calling carrier api") && strings.Contains(m, "transaction still open")
	})
	if blockerBegin == nil || blockerHold == nil || blockerCall == nil {
		return Report{}, errors.New("blocking transaction chain is incomplete")
	}

	chain := []ChainEvent{
		event(*blockerBegin),
		event(*blockerHold),
		event(*blockerCall),
		event(*webRecv),
		event(*appBegin),
		event(*dbLock),
		event(*dbCancel),
		event(*appTimeout),
		event(*appErr),
		event(*webErr),
	}
	sort.SliceStable(chain, func(i, j int) bool { return chain[i].TS < chain[j].TS })

	sku := dbLock.Sku
	if sku == "" {
		sku = "inventory"
	}
	rootCause := fmt.Sprintf(
		"Transaction %s (shipment worker) called the carrier API while holding a row lock on inventory %s; order request %s in transaction %s waited on that lock until its 1500ms statement timeout, so the app and web tier returned 500.",
		blockerTx, sku, req, failedTx,
	)
	return Report{
		IncidentRequestID:   req,
		TerminalStatus:      500,
		BlockingTransaction: blockerTx,
		FailedTransaction:   failedTx,
		RootCause:           rootCause,
		CausalChain:         chain,
	}, nil
}
