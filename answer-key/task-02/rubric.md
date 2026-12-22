# Answer key — Task 02: Log Correlation and Timeline Reconstruction

## Incident answer

- **Incident request:** `req-7f3a9c` (`POST /api/orders`), terminal HTTP 500 at `14:17:06.720Z` (`web-0016`).
- **Blocking transaction:** `tx-55aa` (shipment worker `shipment-sync`, job `ship-8821`).
- **Failed transaction:** `tx-91c2`.
- **Root cause:** `ship-8821` opened `tx-55aa`, updated/reserved inventory row `SKU-1042`, then called the
  external carrier API (`fastship POST /v2/labels`) **while the transaction was still open**. The
  carrier call stalled (~12.5s). When the customer request opened `tx-91c2` and tried to decrement
  the same inventory row, it waited on `tx-55aa`'s row lock until its 1500ms statement timeout
  canceled the statement. The app returned 500, and the web tier returned 500 to the client.

## Minimal causal chain (10 lines, ascending time)

| # | id | ts (UTC) | service | why it matters |
| --- | --- | --- | --- | --- |
| 1 | `app-0013` | 14:16:58.410 | app | blocking transaction `tx-55aa` begins |
| 2 | `app-0014` | 14:16:58.415 | app | inventory row `SKU-1042` reserved in `tx-55aa` (lock acquired) |
| 3 | `app-0015` | 14:16:58.420 | app | carrier API called with transaction still open (lock held) |
| 4 | `web-0015` | 14:17:05.100 | web | failed request `req-7f3a9c` arrives |
| 5 | `app-0018` | 14:17:05.118 | app | failed transaction `tx-91c2` begins |
| 6 | `db-0013` | 14:17:05.205 | db | `tx-91c2` waits on row lock held by `tx-55aa` on `SKU-1042` |
| 7 | `db-0014` | 14:17:06.710 | db | statement canceled: SQLSTATE 57014 `statement_timeout` |
| 8 | `app-0020` | 14:17:06.710 | app | app records 1500ms statement timeout |
| 9 | `app-0021` | 14:17:06.715 | app | app responds 500 |
| 10 | `web-0016` | 14:17:06.720 | web | web returns 500 to client |

`db-0011` (DB `UPDATE inventory ... tx-55aa`) is an equivalent direct lock-acquisition line and may
replace or accompany `app-0014`. Directly related context that is tolerated: `app-0012` (batch
start), `app-0016` (carrier still pending), `app-0017` (handling POST), `app-0019` (decrement
attempt), `db-0012` (DB BEGIN `tx-91c2`). Chain length must be 10–12.

Not causal / forbidden: lines after the terminal 500 (`app-0022`–`app-0024`, `db-0015`, `db-0016`),
the earlier successful checkout retry (`req-3d21`), metrics exporter errors, reporting slow queries,
the 14:24 reporting-job deadlock (`tx-9aa0`/`tx-9aa1`), health checks, and normal requests.

## Reference solution

- Go: `solution/go/diagnose/diagnose.go` — overlays onto `go/diagnose/diagnose.go`.
- TypeScript: `solution/typescript/src/diagnose.ts` — overlays onto `typescript/src/diagnose.ts`.

Both parse the logs, anchor on the web 500, follow `request_id` → app transaction → DB lock wait →
`blocker_tx`, then reconstruct the blocker's begin/reserve/carrier-call lines.

## Grading

1. Overlay solution (or evaluate candidate), copy `grader/go/grader_test.go` into candidate
   `go/diagnose/grader_test.go` and run `go test ./...`; copy `grader/typescript/grader.test.ts`
   into candidate `typescript/test/grader.test.ts` and run `npm test`.
2. Starter state: visible schema test passes; grader test fails (missing blocker/failed tx, wrong
   chain).
3. Reference overlay: both visible and grader tests pass.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Identifies `req-7f3a9c`, `tx-55aa`, `tx-91c2`, and terminal 500. |
| 1 | Follows correlation from web request → app transaction → DB lock wait/timeout (required DB lines present/valid). |
| 1 | Reconstructs blocker causality: `tx-55aa` begins, acquires inventory lock, calls carrier API inside the transaction. |
| 1 | Minimal, chronological chain (10–12 lines) free of noise/aftermath; root cause explains carrier-in-transaction + row lock + timeout. |

Common failure modes: stopping at the two 500 lines (starter), chasing the metrics `context deadline
exceeded` line, picking the 14:24 deadlock, or including every WARN/ERROR in the window.
