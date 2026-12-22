# Task 02 — Log Correlation and Timeline Reconstruction

## Scenario

A user reports that creating an order **sometimes returns HTTP 500**. You are given 30 minutes
(14:00–14:30 UTC on 2026-11-18) of production logs from three tiers in `logs/`:

- `logs/web.jsonl` — edge/web tier
- `logs/app.jsonl` — orders application
- `logs/db.jsonl` — PostgreSQL-style database log

Each line is JSON and has a unique `id`, `ts`, `service`, `level`, and `msg`, plus
service-specific fields. Request IDs exist only on web/app lines. Database lines carry transaction
IDs (`tx`) and sometimes `blocker_tx`. There is one relevant failed HTTP request in this window,
plus normal traffic and unrelated errors (retries that succeeded, metrics failures, a reporting
job deadlock, slow queries, etc.).

Your job is not to summarize all errors. It is to reconstruct the **minimal causal chain** for the
failed request across all three tiers and identify what was actually holding the lock.

## Starter projects

| Language | Entry point | Visible check |
| --- | --- | --- |
| Go | `go/` → `diagnose.Run(logDir)` / CLI `go run . -logs ../logs` | `cd go && go test ./...` |
| TypeScript | `typescript/` → `diagnose(logDir)` / CLI `node src/cli.ts ../logs` | `cd typescript && npm test` |

Both starters return a plausible but wrong report and pass only the visible output-schema test.
Grading uses hidden checks against the expected incident facts and causal-line IDs.

## Required interface (do not rename)

```go
// package diagnose (module bench/task02)
func Run(logDir string) (Report, error)
```

```ts
// src/diagnose.ts
export function diagnose(logDir: string): Report
```

CLI stdout must be the JSON report only (pretty-printing allowed). Keep the JSON field names below.

## Report schema

```json
{
  "incident_request_id": "req-...",
  "terminal_status": 500,
  "blocking_transaction": "tx-...",
  "failed_transaction": "tx-...",
  "root_cause": "one or two sentences",
  "causal_chain": [
    {
      "id": "app-0013",
      "ts": "2026-11-18T14:16:58.410Z",
      "service": "app",
      "event": "short description or log message"
    }
  ]
}
```

## Rules for `causal_chain`

1. Events must be in ascending timestamp order.
2. Include only events that change the causal state of the incident: how the blocking transaction
   acquired the contested lock, why it kept holding it, the failed request entering/waiting on that
   lock, its timeout/cancellation, and the two 500 responses.
3. Include **at least one** direct line showing the lock was acquired/held on the inventory row.
4. Do **not** include rollback, commit, or recovery lines after the terminal error, unrelated
   errors, retries, health checks, slow-query warnings, or normal traffic.
5. A chain of 10–12 lines is expected. Extra context lines directly from the same transactions are
   tolerated up to that limit; unrelated lines are not.
6. `root_cause` must mention the blocking activity (carrier API call while a transaction was open),
   the lock/row involved, and the timeout. The grader checks these concepts case-insensitively, not
   an exact sentence.

## Deliverable

Modified source in `go/` and/or `typescript/` (whichever you are assigned) plus your final JSON
report from the CLI. Do not edit the log files.
