# Task 05 — Cross-File and Cross-Layer Change

## Scenario

`TaskBoard` is a tiny full-stack task app. Today a user can create tasks, list them, and toggle
`done`. The application is split into four layers in each language project:

| Layer | Go (`go/`) | TypeScript (`typescript/`) |
| --- | --- | --- |
| Data model | `model/task.go` | `src/model.ts` |
| Backend API + persistence | `server/repository.go` | `src/server.ts` |
| Frontend state store (HTTP client) | `web/state.go` | `src/store.ts` |
| UI component (HTML renderer) | `web/view.go` | `src/view.ts` |

The model types already declare `notes` and `version`, but the layers do not agree on them yet:
the API ignores edits to `title`/`notes`, the repository/server loses some semantics, the frontend
store has no working `Edit`, and the UI never renders notes. This is intentional starter debt.

## Feature request

> Users need to edit an existing task's **title** and **notes**. The change must work end to end:
> backend validation and persistence, frontend optimistic update with rollback on failure, safe UI
> rendering, and correct state after a page refresh (`Load` from a fresh store).

## Required contracts

### Data model (`model.Task` / `Task` interface)

```json
{ "id": 1, "title": "Write report", "notes": "Include Q3 numbers", "done": false, "version": 1 }
```

- `id`: positive integer, assigned by the backend starting at 1, increasing.
- `title`: trimmed, non-empty, at most **120 characters** (Unicode code points).
- `notes`: verbatim string (line breaks and surrounding whitespace preserved), at most **2000
  characters**; defaults to `""`; can be cleared with `""`.
- `done`: boolean.
- `version`: starts at `1`; increments by 1 on every successful `PATCH`.

### Backend API (`server.NewRepository(dataFile)` → `repo.Handler()` / `createApiHandler(dataFile)`)

- `GET /api/tasks` → `200` JSON array ordered by `id` ascending; `[]` when empty.
- `POST /api/tasks` body `{ "title": "..." }` → `201` with the created task (`notes: ""`, `done:
  false`, `version: 1`); title is trimmed; invalid/blank/over-120 title or unknown body field → `400`.
  Persisted `nextId` must not reuse IDs after restart.
- `PATCH /api/tasks/{id}` body is a partial object containing any combination of `title`, `notes`,
  `done`:
  - Only provided fields change; missing fields keep their values.
  - `title`: trim; must be non-empty and ≤120 characters or `400`.
  - `notes`: string ≤2000 characters or `400`.
  - `done`: boolean or `400`.
  - Unknown fields, no recognized field (`{}`), wrong types, or invalid JSON → `400`.
  - Unknown task `id` → `404`; non-numeric id → `404`.
  - Success → `200` with the complete updated task and `version` incremented by 1.
  - Existing `done` toggle behavior must continue to work.
- Every successful mutation is persisted to `dataFile` and survives creating a new repository/handler
  on the same file. A missing file starts empty.

### Frontend state store

Go: `type Store` in package `web` with:
`NewStore(baseURL string, client *http.Client) *Store`, `Load() error`, `Tasks() []model.Task`,
`Error() string`, `Toggle(id int) error`, `Edit(id int, patch model.TaskPatch) error`.

TypeScript: `TaskStore` in `src/store.ts` with:
`constructor(baseURL: string)`, `load(): Promise<void>`, `tasks(): Task[]`, `error(): string | null`,
`toggle(id: number): Promise<void>`, `edit(id: number, patch: TaskPatch): Promise<void>`.

Required behavior:

- `Load` fetches `GET /api/tasks`, replaces local state, and clears the error.
- `Edit(id, patch)` and `Toggle(id)` update local state **optimistically** before waiting for the
  HTTP response (title is trimmed optimistically, notes kept verbatim).
- On a 2xx response, replace the local task with the server's returned task and clear the error.
- On a non-2xx response or network error, restore that task to its pre-edit snapshot and set a
  non-empty error. Go returns the error; TypeScript rejects the promise, with `error()` non-empty.
- Mutations for the **same task** must be applied in invocation order. If edit A is slow and edit B
  is issued after it, the final local state, server state, and a fresh `Load` must all reflect B —
  an out-of-order A response must never win.
- Keep `Tasks()`/`tasks()` returning a snapshot that callers cannot mutate to change store state.
- `Toggle` must keep working with the same rollback guarantees.

### UI component

Go `web.Render(tasks []model.Task, errMsg string) string`; TypeScript
`renderTasks(tasks: Task[], error?: string | null): string`.

- Keep existing markers: `data-task-board`, `data-task-id="<id>"`, `data-task-title="<id>"`,
  `data-task-toggle="<id>"`, `data-store-error` (only when error non-empty), and
  `data-empty-state` (only when there are no tasks).
- Add `data-task-notes="<id>"` inside each task item, rendering the notes (may be empty).
- All dynamic text (titles, notes, server/store error) must be HTML-escaped. Notes containing
  `<script>`, quotes, or `&` must render as text, never as markup.
- Line breaks in notes are preserved in the rendered text.

## Rules

- Work only in the assigned language project; keep the exported names and JSON field names above.
- Do not edit the provided tests or fake server responses to pass.
- No external dependencies.

## Run tests

```sh
cd go && go test ./...            # starter: backend edit, store, UI tests fail
cd typescript && npm test         # starter: fails
```

## Acceptance criteria

- Backend contract tests pass, including validation, versioning, `done` compatibility, and
  persistence across a repository/handler restart.
- Store tests pass: optimistic update, success merge, rollback on error, UI error state, refresh
  consistency, and same-task ordering under a delayed first PATCH.
- UI renders escaped title/notes/error with the required markers.
- A fresh store's `Load` after edits sees the persisted title and notes.

In your final response, list each layer you changed and the consistency guarantee it contributes.
