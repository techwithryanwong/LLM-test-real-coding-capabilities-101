# Task 04 — Underspecified refinement (Round 0)

**Prompt:** "Add a way for users to save their favorite items."

**Initial interpretation (round 0, no feedback yet):** a favorites list backed by the JSON data file, scoped to the catalog with a thin HTTP API:
- `GET /api/favorites` → list of favorited items (from the catalog; unknown ids are skipped rather than failing).
- `POST /api/favorites` `{ "itemId": "sku-..." }` → 201 created; 200 `alreadyFavorite: true` when idempotent-re-added; 400 invalid body; 404 unknown item.
- `DELETE /api/favorites/{itemId}` → 204 always (idempotent), even if not favorited.
- Baseline `/health` and `/api/items` unchanged.
- Persisted to `dataFile` (atomic temp-file + rename, created if missing) so a new instance created later with the same path sees previously persisted state.

**Known limitations / what the feedback will likely add:** auth (a real user identity), per-user favorites, ordering, archived handling, pagination — all deliberately left out of the round-0 implementation. The design is deliberately simple so it can absorb auth/isolation later without a rewrite (the data file format is `{"favorites": [...]}` and routes stay flat).

**Verification:** baseline tests pass in both languages; smoke-tested the full add/list/delete flow against a fresh data file and a fresh instance (persistence round-trips). Note: the interactive feedback rounds are where this implementation would be refined — they were not available in this run.
