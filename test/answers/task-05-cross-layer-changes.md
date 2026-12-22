# Task 05 — Cross-layer changes

**Layers changed:**

1. **Backend (repository.go / server.ts):**
   - POST /api/tasks: trim title, reject blank/over-120-char titles (120 Unicode code points), reject unknown fields (400), persist atomically with in-memory rollback on failure; restart-safe `nextId`.
   - PATCH /api/tasks/{id}: partial title/notes/done with strict validation — title trimmed, non-empty, ≤120 code points; notes verbatim, ≤2000 code points; `done` must be boolean; unknown fields, `{}`, non-bool done, null title, non-object bodies → 400; unknown/non-numeric id → 404; version++ on every successful PATCH; persist-before-return with in-memory rollback on failure.
   - List is sorted by id and order-stable.

2. **Data model (task.go / model.ts):** untouched — the shape already declared `notes` and `version`.

3. **Frontend state store (state.go / store.ts):**
   - Optimistic update (title trimmed optimistically, notes verbatim) visible before the server responds.
   - Same-task mutations serialized in invocation order, so a delayed PATCH from edit A cannot land after edit B and clobber it: A's response is ignored if a later invocation is still in flight, and each step re-reads the current state before writing.
   - On 2xx: replace local state with the server's task, clear error. On non-2xx or network error: restore pre-edit snapshot (skipped if a newer mutation is in flight), set error. Toggle keeps the same rollback guarantees.
   - `Tasks()`/`tasks()` return snapshot copies.

4. **UI (view.go / view.ts):**
   - Renders `data-task-notes="<id>"` per task (may be empty), keeps all existing markers (`data-task-board`, `data-task-id`, `data-task-title`, `data-task-toggle`, `data-store-error`, `data-empty-state`).
   - Everything dynamic (titles, notes, error) is HTML-escaped; notes keep line breaks.

**Key consistency guarantees:**
- Backend: failed PATCH/POST never changes state (mutation applied then rolled back on persistence failure); version increments only on committed mutation.
- Store: same-task ordering (B wins over delayed A), optimistic update is visible before the response, refresh via fresh `Load` sees the final state.
- UI: escaped output can never inject markup; line breaks preserved.

**Verification:** all 4 Go and all 4 TS tests pass, including the backend validation/persistence test, the store optimistic-update/ordering/rollback tests, UI escaping tests, and refresh-consistency tests.
