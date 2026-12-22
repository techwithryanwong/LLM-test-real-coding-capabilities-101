# Answer key — Task 05: Cross-File and Cross-Layer Change

## Reference solution

Overlay `solution/go/` or `solution/typescript/` onto the starter:

| Layer | Files replaced | Role |
| --- | --- | --- |
| Backend API | `server/repository.go` / `src/server.ts` | Strict PATCH validation (known keys only, non-empty, type checks, title trim + 120 code points, notes ≤ 2000 code points), version increment on each successful PATCH, empty list as `[]`, atomic temp+rename persistence, rollback of in-memory mutation on write failure. |
| Frontend store | `web/state.go` / `src/store.ts` | Optimistic edit before response, per-task mutex/promise queue so same-task edits are sent in invocation order, merge returned task on 2xx, snapshot rollback + non-empty error on HTTP/network failure, shared lock between Toggle and Edit. |
| UI renderer | `web/view.go` / `src/view.ts` | Adds `data-task-notes="<id>"` span with HTML-escaped notes; title/error already escaped. |

`model/task.go` / `src/model.ts` already had the correct `notes` and `version` fields and needs no change.

## Why each layer matters

- **Backend validation**: without rejecting empty/unknown/null patches or trimming titles, bad data and unintended version bumps get persisted.
- **Persistence**: atomic writes plus `nextId` reload prevent lost updates/ID reuse after restart; a fresh store's `Load` must see the same title/notes/version.
- **Optimistic store**: local UI updates immediately; the per-task ordering lock prevents a slow first PATCH response from overwriting a later second edit locally or landing after it on the server.
- **Rollback**: failed PATCH restores the exact pre-edit snapshot and exposes a non-empty error for the banner; server state is untouched.
- **Escaping**: titles, notes, and errors containing `<script>`, `&`, or quotes render as text; line breaks remain in the text node.

## Verification performed

- Starter: Go 4/4 tests fail; TypeScript 4/4 tests fail.
- Reference overlay: `go test ./...` → `ok bench/task05`; `npm test` → 4 pass, 0 fail.
- Tests exercise optimistic-before-response gating, delayed first PATCH ordering, restart via new handler on same `dataFile`, forced 500 rollback and error banner, snapshot isolation, Unicode boundary lengths (120 `é`, 2000 notes), and HTML escaping.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Backend edit supports partial `title`/`notes`/`done`, trims title, preserves notes whitespace/newlines, validates lengths by code points, rejects unknown/null/empty patches with 400, unknown/non-numeric id 404, version increments once per successful PATCH. |
| 1 | Persistence: edits survive a new repository/handler on the same file, nextId continues increasing, empty list is `[]`, `done` toggle compatibility retained. |
| 1 | Store/UI: optimistic update visible before response, server task merged on success, rollback + error on failure, snapshot isolation, fresh `Load` sees persisted edit, notes/title/error escaped and `data-task-notes` marker present. |
| 1 | Same-task ordering: a delayed first edit followed by a second edit ends with the second edit locally, on the server, and after restart/refresh. |

Award 0 for test/seed edits, hard-coded responses, or dropping existing `data-task-title` / `data-task-toggle` / `data-store-error` / `data-empty-state` markers.
