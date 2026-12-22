import fs from 'node:fs';
import path from 'node:path';
import type { IncomingMessage, ServerResponse } from 'node:http';
import type { Task } from './model.ts';

interface PersistedState {
  nextId?: number;
  tasks?: Task[];
}

type Handler = (req: IncomingMessage, res: ServerResponse) => Promise<void>;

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
    fs.mkdirSync(path.dirname(dataFile), { recursive: true });
    // Starter persistence is a plain write.
    fs.writeFileSync(dataFile, JSON.stringify({ nextId, tasks }, null, 2), 'utf8');
  };

  return async (req, res) => {
    const url = new URL(req.url ?? '/', 'http://localhost');
    const method = req.method ?? 'GET';

    if (method === 'GET' && url.pathname === '/api/tasks') {
      sendJson(res, 200, tasks);
      return;
    }

    if (method === 'POST' && url.pathname === '/api/tasks') {
      let body: Record<string, unknown>;
      try {
        const raw = JSON.parse(await readBody(req)) as unknown;
        if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) throw new Error('object required');
        body = raw as Record<string, unknown>;
      } catch {
        sendError(res, 400, 'invalid body');
        return;
      }
      const keys = Object.keys(body);
      if (keys.some((k) => k !== 'title')) {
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
      const task: Task = { id: nextId, title, notes: '', done: false, version: 1 };
      nextId += 1;
      tasks.push(task);
      save();
      sendJson(res, 201, task);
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
      let body: Record<string, unknown>;
      try {
        const raw = JSON.parse(await readBody(req)) as unknown;
        if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) throw new Error('object required');
        body = raw as Record<string, unknown>;
      } catch {
        sendError(res, 400, 'invalid patch');
        return;
      }
      const task = tasks.find((t) => t.id === id);
      if (!task) {
        sendError(res, 404, 'task not found');
        return;
      }
      for (const key of Object.keys(body)) {
        if (!['title', 'notes', 'done'].includes(key)) {
          sendError(res, 400, 'unknown field');
          return;
        }
      }
      // Starter: only completion toggling is wired up. Title/notes edits are ignored.
      if (body.done !== undefined) {
        if (typeof body.done !== 'boolean') {
          sendError(res, 400, 'done must be boolean');
          return;
        }
        task.done = body.done;
        task.version += 1;
        save();
      }
      sendJson(res, 200, task);
      return;
    }

    sendError(res, 404, 'not found');
  };
}
