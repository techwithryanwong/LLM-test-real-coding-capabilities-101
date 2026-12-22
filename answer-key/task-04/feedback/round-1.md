Thanks for the first pass — it needs a few product constraints before we can ship it:

- **Favorites are per-user.** Identify the caller from the `X-User-Id` request header (trim surrounding whitespace; missing or blank gets `401`). A user must never see or change another user's favorites.
- **Use these endpoints:** `POST /api/favorites/{itemId}` to save a favorite and `GET /api/favorites` to list the current user's favorites.
- `POST /api/favorites/{itemId}`:
  - an unknown catalog item returns `404`;
  - the first successful save returns `201` (any JSON body is fine);
  - saving an item that is already a favorite is idempotent: return `200` (or another 2xx), do not create a duplicate, and do not move/reorder it.
- `GET /api/favorites` returns `200` with a JSON array of full catalog item objects (`id`, `name`, `priceCents`, `archived`) for the current user only.
- **Persistence:** favorites must survive a server restart. A new app instance created with the same `dataFile` path must load the saved favorites. The file might not exist yet on first start.
- Keep `/health`, `/api/items`, and the exported constructors/classes unchanged.
