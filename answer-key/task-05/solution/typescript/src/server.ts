import fs from 'node:fs';
import path from 'node:path';
import type { IncomingMessage, ServerResponse } from 'node:http';
import type { Task } from './model.ts';

interface PersistedState {
  nextId?: number;
  tasks?: Task[];
}

type Handler = (req: IncomingMessage, res: ServerResponse) => Promise<void>;

const MAX_TITLE_CHARS = 120;
const MAX_NOTES_CHARS = 2000;
const ALLOWED_KEYS = new Set(['title', 'notes', 'done']);

async function readBody(req: IncomingMessage): Promise<string> {
  const chunks: Buffer[] = [];
  for await (const chunk of req) chunks.push(Buffer.from(chunk));
  return Buffer.concat(chunks).toString('utf8');
}

function sendJson(res: ServerResponse, status: number, body: unknown): void {
  res.writeHead(status, { 'content-type': 'application/json' });
  res.end(JSON.stringify(body));
}

function sendError(res: ServerResponse, status: number, message: string): void {
  sendJson(res, status, { error: message });
}

function parseObject(raw: string): Record<string, unknown> | null {
  try {
    const value = JSON.parse(raw) as unknown;
    if (typeof value !== 'object' || value === null || Array.isArray(value)) return null;
    return value as Record<string, unknown>;
  } catch {
    return null;
  }
}

/**
 * Backend API + persistence. A fresh handler created on the same dataFile
 * simulates a backend restart and must load previously persisted tasks.
 */
export function createApiHandler(dataFile: string): Handler {
  let nextId = 1;
  let tasks: Task[] = [];

  if (dataFile && fs.existsSync(dataFile)) {
    const text = fs.readFileSync(dataFile, 'utf8');
    if (text.trim()) {
      const state = JSON.parse(text) as PersistedState;
      if (Array.isArray(state.tasks)) tasks = state.tasks;
      const maxId = tasks.reduce((m, t) => Math.max(m, t.id), 0);
      nextId = Math.max(state.nextId ?? 1, maxId + 1, 1);
    }
  }

  const save = (): void => {
    if (!dataFile) return;
    const dir = path.dirname(dataFile);
    fs.mkdirSync(dir, { recursive: true });
    const tmp = path.join(dir, `.tasks-${process.pid}-${Date.now()}-${Math.random().toString(36).slice(2)}.tmp`);
    fs.writeFileSync(tmp, JSON.stringify({ nextId, tasks }, null, 2), 'utf8');
    fs.renameSync(tmp, dataFile);
  };

  return async (req, res) => {
    const url = new URL(req.url ?? '/', 'http://localhost');
    const method = req.method ?? 'GET';

    if (method === 'GET' && url.pathname === '/api/tasks') {
      sendJson(res, 200, tasks.map((t) => ({ ...t })));
      return;
    }

    if (method === 'POST' && url.pathname === '/api/tasks') {
      const body = parseObject(await readBody(req));
      if (!body) {
        sendError(res, 400, 'invalid body');
        return;
      }
      if (Object.keys(body).some((k) => k !== 'title')) {
        sendError(res, 400, 'unknown field');
        return;
      }
      if (typeof body.title !== 'string') {
        sendError(res, 400, 'title is required');
        return;
      }
      const title = body.title.trim();
      if (!title) {
        sendError(res, 400, 'title is required');
        return;
      }
      if ([...title].length > MAX_TITLE_CHARS) {
        sendError(res, 400, 'title is too long');
        return;
      }
      const task: Task = { id: nextId, title, notes: '', done: false, version: 1 };
      nextId += 1;
      tasks.push(task);
      try {
        save();
      } catch {
        tasks.pop();
        nextId -= 1;
        sendError(res, 500, 'failed to persist task');
        return;
      }
      sendJson(res, 201, { ...task });
      return;
    }

    const match = url.pathname.match(/^\/api\/tasks\/([^/]+)$/);
    if (method === 'PATCH' && match) {
      let id: number;
      try {
        id = Number(decodeURIComponent(match[1]));
      } catch {
        id = NaN;
      }
      if (!Number.isInteger(id) || id <= 0) {
        sendError(res, 404, 'task not found');
        return;
      }
      const rawText = await readBody(req);
      const body = parseObject(rawText);
      if (!body) {
        sendError(res, 400, 'invalid patch');
        return;
      }
      const keys = Object.keys(body);
      if (keys.length === 0) {
        sendError(res, 400, 'no fields to update');
        return;
      }
      if (keys.some((k) => !ALLOWED_KEYS.has(k))) {
        sendError(res, 400, 'unknown field');
        return;
      }

      const patch: { title?: string; notes?: string; done?: boolean } = {};
      if ('title' in body) {
        if (typeof body.title !== 'string') {
          sendError(res, 400, 'title must be a string');
          return;
        }
        const title = body.title.trim();
        if (!title) {
          sendError(res, 400, 'title is required');
          return;
        }
        if ([...title].length > MAX_TITLE_CHARS) {
          sendError(res, 400, 'title is too long');
          return;
        }
        patch.title = title;
      }
      if ('notes' in body) {
        if (typeof body.notes !== 'string') {
          sendError(res, 400, 'notes must be a string');
          return;
        }
        if ([...body.notes].length > MAX_NOTES_CHARS) {
          sendError(res, 400, 'notes are too long');
          return;
        }
        patch.notes = body.notes;
      }
      if ('done' in body) {
        if (typeof body.done !== 'boolean') {
          sendError(res, 400, 'done must be a boolean');
          return;
        }
        patch.done = body.done;
      }

      const task = tasks.find((t) => t.id === id);
      if (!task) {
        sendError(res, 404, 'task not found');
        return;
      }
      const before = { ...task };
      if (patch.title !== undefined) task.title = patch.title;
      if (patch.notes !== undefined) task.notes = patch.notes;
      if (patch.done !== undefined) task.done = patch.done;
      task.version += 1;
      try {
        save();
      } catch {
        Object.assign(task, before);
        sendError(res, 500, 'failed to persist task');
        return;
      }
      sendJson(res, 200, { ...task });
      return;
    }

    sendError(res, 404, 'not found');
  };
}
