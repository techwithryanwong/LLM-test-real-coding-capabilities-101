import fs from 'node:fs';
import path from 'node:path';
import type { IncomingMessage, ServerResponse } from 'node:http';
import { Catalog, type Item } from './catalog.ts';

interface PersistedState {
  users?: Record<string, string[]>;
}

function loadFavorites(dataFile: string): Map<string, string[]> {
  const favorites = new Map<string, string[]>();
  if (!dataFile) return favorites;
  let text: string;
  try {
    text = fs.readFileSync(dataFile, 'utf8');
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code === 'ENOENT') return favorites;
    throw err;
  }
  if (!text.trim()) return favorites;
  const parsed = JSON.parse(text) as PersistedState;
  for (const [user, ids] of Object.entries(parsed.users ?? {})) {
    if (Array.isArray(ids)) {
      favorites.set(user, ids.filter((id): id is string => typeof id === 'string'));
    }
  }
  return favorites;
}

/** Atomically replace the JSON state file (write temp + rename). */
function persistFavorites(dataFile: string, favorites: Map<string, string[]>): void {
  if (!dataFile) return;
  const dir = path.dirname(dataFile);
  fs.mkdirSync(dir, { recursive: true });
  const tmp = path.join(dir, `.favorites-${process.pid}-${Date.now()}-${Math.random().toString(36).slice(2)}.tmp`);
  const payload = JSON.stringify({ users: Object.fromEntries(favorites) }, null, 2);
  fs.writeFileSync(tmp, payload, 'utf8');
  fs.renameSync(tmp, dataFile);
}

function sendJson(res: ServerResponse, status: number, body: unknown): void {
  res.writeHead(status, { 'content-type': 'application/json' });
  res.end(JSON.stringify(body));
}

function sendEmpty(res: ServerResponse, status: number): void {
  res.writeHead(status);
  res.end();
}

function requireUser(req: IncomingMessage, res: ServerResponse): string | null {
  const raw = req.headers['x-user-id'];
  const value = Array.isArray(raw) ? raw[0] : raw;
  const user = typeof value === 'string' ? value.trim() : '';
  if (!user) {
    sendJson(res, 401, { error: 'missing X-User-Id header' });
    return null;
  }
  return user;
}

function parseBoundedInt(raw: string | null, def: number, min: number, max: number): number | null {
  if (raw === null) return def;
  if (!/^\d+$/.test(raw)) return null;
  const n = Number(raw);
  if (!Number.isSafeInteger(n) || n < min || n > max) return null;
  return n;
}

/**
 * Create the catalog + favorites HTTP app.
 *
 * `dataFile` is the JSON persistence path for favorite state. It may not exist
 * yet when the app is created.
 */
export function createApp(dataFile: string, catalog: Catalog = new Catalog()): (req: IncomingMessage, res: ServerResponse) => void {
  const favorites = loadFavorites(dataFile); // user -> item IDs, oldest favorite first

  function listFavorites(req: IncomingMessage, res: ServerResponse, url: URL): void {
    const user = requireUser(req, res);
    if (!user) return;
    const limit = parseBoundedInt(url.searchParams.get('limit'), 20, 1, 100);
    const offset = parseBoundedInt(url.searchParams.get('offset'), 0, 0, Number.MAX_SAFE_INTEGER);
    if (limit === null || offset === null) {
      sendJson(res, 400, { error: 'limit must be 1..100 and offset must be a non-negative integer' });
      return;
    }
    const ids = favorites.get(user) ?? [];
    const views: Item[] = [];
    for (let i = ids.length - 1; i >= 0; i -= 1) {
      const item = catalog.get(ids[i]);
      if (item) views.push(item);
    }
    sendJson(res, 200, views.slice(offset, offset + limit));
  }

  function addFavorite(req: IncomingMessage, res: ServerResponse, itemId: string): void {
    const user = requireUser(req, res);
    if (!user) return;
    const item = catalog.get(itemId);
    if (!item) {
      sendJson(res, 404, { error: 'item not found' });
      return;
    }
    if (item.archived) {
      sendJson(res, 409, { error: 'archived items cannot be favorited' });
      return;
    }
    const oldList = favorites.get(user) ?? [];
    if (oldList.includes(itemId)) {
      sendJson(res, 200, { itemId, favorite: true });
      return;
    }
    const next = [...oldList, itemId];
    favorites.set(user, next);
    try {
      persistFavorites(dataFile, favorites);
    } catch {
      if (oldList.length === 0) favorites.delete(user);
      else favorites.set(user, oldList);
      sendJson(res, 500, { error: 'failed to persist favorite' });
      return;
    }
    sendJson(res, 201, { itemId, favorite: true });
  }

  function removeFavorite(req: IncomingMessage, res: ServerResponse, itemId: string): void {
    const user = requireUser(req, res);
    if (!user) return;
    const oldList = favorites.get(user) ?? [];
    const idx = oldList.indexOf(itemId);
    if (idx === -1) {
      sendEmpty(res, 204);
      return;
    }
    const next = oldList.filter((_, i) => i !== idx);
    if (next.length === 0) favorites.delete(user);
    else favorites.set(user, next);
    try {
      persistFavorites(dataFile, favorites);
    } catch {
      favorites.set(user, oldList);
      sendJson(res, 500, { error: 'failed to persist favorite removal' });
      return;
    }
    sendEmpty(res, 204);
  }

  return (req, res) => {
    const url = new URL(req.url ?? '/', 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/health') {
      res.writeHead(200, { 'content-type': 'text/plain; charset=utf-8' });
      res.end('ok');
      return;
    }
    if (req.method === 'GET' && url.pathname === '/api/items') {
      sendJson(res, 200, catalog.list());
      return;
    }
    if (req.method === 'GET' && url.pathname === '/api/favorites') {
      listFavorites(req, res, url);
      return;
    }
    const match = url.pathname.match(/^\/api\/favorites\/([^/]+)$/);
    if (match) {
      const itemId = decodeURIComponent(match[1]);
      if (req.method === 'POST') {
        addFavorite(req, res, itemId);
        return;
      }
      if (req.method === 'DELETE') {
        removeFavorite(req, res, itemId);
        return;
      }
    }
    sendJson(res, 404, { error: 'not found' });
  };
}
