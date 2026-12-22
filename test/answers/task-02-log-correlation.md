# Task 02 — Log correlation

**Root cause:** one relevant failed HTTP request (`req-7f3a9c` → tx-91c2) timed out on a lock held by the unrelated shipment batch (`tx-55aa`). The shipment batch opened a DB transaction, reserved the inventory row SKU-1042, and then called the carrier API (`POST /v2/labels`) with the transaction still open, holding the row lock for ~12.5s. The failed request decremented inventory for the same SKU-1042, hit the 1500ms statement timeout while waiting for the lock, was cancelled (SQLSTATE 57014), rolled back, and the web tier responded 500.

**Steps taken:**
1. Parsed web.jsonl for the single 500-returning request: `req-7f3a9c` (web-0015 → web-0016).
2. Followed `req-7f3a9c` through the app tier: `tx-91c2` (app-0017/0018 → app-0019 decrementing inventory → app-0020 timeout → app-0021 500).
3. Followed the DB tier for `tx-91c2`: `db-0013` lock wait (`blocker_tx: tx-55aa`) and `db-0014` statement cancel.
4. Followed `tx-55aa` to identify the blocking activity: `app-0013` begin → `app-0014` inventory reservation → `db-0011` UPDATE inventory → `app-0015` carrier API call with the transaction still open.
5. Built a chain of 12 events (chronological, no aftermath/noise lines) and excluded commit/rollback/recovery after the terminal error.

**Verification:** the final JSON report (identical in Go and TS) was generated from the CLI: `go run . -logs ../logs` and the TS equivalent — both print `incident_request_id: req-7f3a9c`, `terminal_status: 500`, `blocking_transaction: tx-55aa`, `failed_transaction: tx-91c2`. `go test ./...` and `npm test` pass. Full report is in `answers/task-02-report.json`.
