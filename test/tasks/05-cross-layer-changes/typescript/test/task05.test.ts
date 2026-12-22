import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createApiHandler } from '../src/server.ts';
import { TaskStore } from '../src/store.ts';
import { renderTasks } from '../src/view.ts';
import type { Task, TaskPatch } from '../src/model.ts';

async function startBase(
  dataFile: string,
  wrap?: (req: http.IncomingMessage, res: http.ServerResponse) => boolean,
): Promise<{ url: string; close: () => Promise<void> }> {
  const inner = createApiHandler(dataFile);
  const server = http.createServer((req, res) => {
    if (wrap && wrap(req, res)) return;
    void inner(req, res);
  });
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address() as { port: number };
  return {
    url: `http://127.0.0.1:${port}`,
    close: () => new Promise<void>((resolve, reject) => server.close((err) => (err ? reject(err) : resolve()))),
  };
}

async function request(method: string, url: string, body?: unknown): Promise<{ status: number; text: string }> {
  const init: RequestInit = { method };
  if (body !== undefined) {
    init.headers = { 'content-type': 'application/json' };
    init.body = typeof body === 'string' ? body : JSON.stringify(body);
  }
  const res = await fetch(url, init);
  return { status: res.status, text: await res.text() };
}

const decodeTask = (text: string): Task => JSON.parse(text) as Task;

test('backend: edit validation, versioning, persistence', async (t) => {
  const dataFile = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'task05-')), 'nested', 'tasks.json');
  const base = await startBase(dataFile);
  t.after(async () => { await base.close(); });

  let res = await request('GET', `${base.url}/api/tasks`);
  assert.equal(res.status, 200);
  assert.equal(res.text.trim(), '[]');

  res = await request('POST', `${base.url}/api/tasks`, { title: '  Write report  ' });
  assert.equal(res.status, 201, res.text);
  let task = decodeTask(res.text);
  assert.deepEqual(task, { id: 1, title: 'Write report', notes: '', done: false, version: 1 });

  for (const [name, payload] of Object.entries({
    'blank title': { title: '   ' },
    'long title': { title: 'x'.repeat(121) },
    'unknown field': { title: 'Ok', notes: 'nope' },
  })) {
    const r = await request('POST', `${base.url}/api/tasks`, payload);
    assert.equal(r.status, 400, `POST ${name}`);
  }

  res = await request('POST', `${base.url}/api/tasks`, { title: 'Plan sprint' });
  assert.equal(res.status, 201);
  assert.equal(decodeTask(res.text).id, 2);

  res = await request('PATCH', `${base.url}/api/tasks/1`, { title: '  Ship report  ', notes: 'Line 1\n  Line 2  ' });
  assert.equal(res.status, 200, res.text);
  task = decodeTask(res.text);
  assert.equal(task.title, 'Ship report');
  assert.equal(task.notes, 'Line 1\n  Line 2  ');
  assert.equal(task.done, false);
  assert.equal(task.version, 2);

  res = await request('PATCH', `${base.url}/api/tasks/1`, { done: true });
  assert.equal(res.status, 200);
  task = decodeTask(res.text);
  assert.deepEqual(task, { id: 1, title: 'Ship report', notes: 'Line 1\n  Line 2  ', done: true, version: 3 });

  res = await request('PATCH', `${base.url}/api/tasks/1`, { notes: '' });
  assert.equal(res.status, 200);
  task = decodeTask(res.text);
  assert.deepEqual(task, { id: 1, title: 'Ship report', notes: '', done: true, version: 4 });

  const invalid: Record<string, unknown> = {
    'empty object': {},
    'unknown field': { priority: 3 },
    'blank title': { title: '   ' },
    'long title': { title: 'x'.repeat(121) },
    'long notes': { notes: 'n'.repeat(2001) },
    'wrong done type': { done: 'yes' },
    'null title': { title: null },
  };
  for (const [name, payload] of Object.entries(invalid)) {
    const r = await request('PATCH', `${base.url}/api/tasks/1`, payload);
    assert.equal(r.status, 400, `PATCH ${name}: ${r.text}`);
  }
  assert.equal((await request('PATCH', `${base.url}/api/tasks/999`, { notes: 'x' })).status, 404);
  assert.equal((await request('PATCH', `${base.url}/api/tasks/not-a-number`, { notes: 'x' })).status, 404);

  res = await request('GET', `${base.url}/api/tasks`);
  let tasks = JSON.parse(res.text) as Task[];
  assert.equal(tasks.length, 2);
  assert.equal(tasks[0].version, 4);
  assert.equal(tasks[0].title, 'Ship report');
  assert.equal(tasks[0].notes, '');

  // Boundary lengths and Unicode code-point counting.
  res = await request('PATCH', `${base.url}/api/tasks/2`, { title: 'Sprint planning', notes: 'Owner: Ada' });
  assert.equal(res.status, 200);
  assert.equal(decodeTask(res.text).version, 2);
  res = await request('PATCH', `${base.url}/api/tasks/2`, { title: 'é'.repeat(120), notes: 'n'.repeat(2000) });
  assert.equal(res.status, 200, res.text);
  task = decodeTask(res.text);
  assert.equal(task.version, 3);
  assert.equal([...task.title].length, 120);
  assert.equal([...task.notes].length, 2000);

  // Refresh: fresh handler on same file sees data and nextId.
  const base2 = await startBase(dataFile);
  t.after(async () => { await base2.close(); });
  res = await request('GET', `${base2.url}/api/tasks`);
  tasks = JSON.parse(res.text) as Task[];
  assert.equal(tasks.length, 2);
  assert.equal(tasks[0].id, 1);
  assert.equal(tasks[0].title, 'Ship report');
  assert.equal(tasks[0].notes, '');
  assert.equal(tasks[0].done, true);
  assert.equal(tasks[0].version, 4);
  assert.equal(tasks[1].title, 'é'.repeat(120));
  assert.equal(tasks[1].version, 3);
  res = await request('POST', `${base2.url}/api/tasks`, { title: 'Third task' });
  assert.equal(res.status, 201);
  assert.equal(decodeTask(res.text).id, 3);
});

test('frontend store, UI escaping, refresh, rollback', async (t) => {
  const dataFile = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'task05-')), 'tasks.json');
  const base = await startBase(dataFile);
  t.after(async () => { await base.close(); });
  for (const title of ['Write report', 'Plan sprint']) {
    const r = await request('POST', `${base.url}/api/tasks`, { title });
    assert.equal(r.status, 201, r.text);
  }

  const store = new TaskStore(base.url);
  await store.load();
  assert.equal(store.tasks().length, 2);
  assert.equal(store.error(), null);
  const snapshot = store.tasks();
  snapshot[0].title = 'mutated outside';
  assert.equal(store.tasks()[0].title, 'Write report');

  const maliciousNotes = 'Include <b>Q3</b> & "Q4" <script>alert(1)</script>\nNext line';
  await store.edit(1, { title: '  Ship Q3 report  ', notes: maliciousNotes });
  assert.equal(store.error(), null);
  const edited = store.tasks()[0];
  assert.equal(edited.title, 'Ship Q3 report');
  assert.equal(edited.notes, maliciousNotes);
  assert.equal(edited.version, 2);

  const html = renderTasks(store.tasks(), store.error());
  for (const want of ['data-task-notes="1"', 'data-task-title="1">Ship Q3 report</span>', '&lt;script&gt;alert(1)&lt;/script&gt;', '&lt;b&gt;Q3&lt;/b&gt;', '&amp;', 'Next line']) {
    assert.ok(html.includes(want), `rendered HTML missing ${want}:\n${html}`);
  }
  for (const forbidden of ['<script>alert(1)</script>', '<b>Q3</b>']) {
    assert.ok(!html.includes(forbidden), `rendered HTML contains unescaped ${forbidden}:\n${html}`);
  }

  // Page refresh: brand new store loads persisted edit.
  const refreshed = new TaskStore(base.url);
  await refreshed.load();
  const reloaded = refreshed.tasks()[0];
  assert.equal(reloaded.title, 'Ship Q3 report');
  assert.equal(reloaded.notes, maliciousNotes);
  assert.equal(reloaded.version, 2);

  // Forced failure on task 2 PATCH -> rollback, error, UI error.
  const failing = await startBase(dataFile, (req, res) => {
    if (req.method === 'PATCH' && req.url === '/api/tasks/2') {
      res.writeHead(500, { 'content-type': 'application/json' });
      res.end(JSON.stringify({ error: 'forced failure' }));
      return true;
    }
    return false;
  });
  t.after(async () => { await failing.close(); });
  const failingStore = new TaskStore(failing.url);
  await failingStore.load();
  const before = failingStore.tasks()[1];
  await assert.rejects(() => failingStore.edit(2, { notes: 'should not stick' }));
  assert.ok(failingStore.error(), 'error() should be non-empty after failed edit');
  assert.deepEqual(failingStore.tasks()[1], before);
  const failedHTML = renderTasks(failingStore.tasks(), failingStore.error());
  assert.ok(failedHTML.includes('data-store-error'));
  assert.ok(!failedHTML.includes('should not stick'));

  const fresh = new TaskStore(base.url);
  await fresh.load();
  assert.equal(fresh.tasks()[1].notes, '');

  // UI edge cases.
  const emptyHTML = renderTasks([], null);
  assert.ok(emptyHTML.includes('data-empty-state'));
  assert.ok(!emptyHTML.includes('data-task-id='));
  const errorHTML = renderTasks([{ id: 9, title: '<img src=x onerror=alert(1)>', notes: '', done: false, version: 1 }], '<script>boom</script>');
  assert.ok(!errorHTML.includes('<script>boom</script>'));
  assert.ok(!errorHTML.includes('<img src=x'));
  assert.ok(errorHTML.includes('data-store-error'));
  assert.ok(errorHTML.includes('data-task-notes="9"'));
});

test('frontend: optimistic update visible before response', async (t) => {
  const dataFile = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'task05-')), 'tasks.json');
  const seed = await startBase(dataFile);
  t.after(async () => { await seed.close(); });
  assert.equal((await request('POST', `${seed.url}/api/tasks`, { title: 'Optimistic task' })).status, 201);

  let release!: () => void;
  const gate = new Promise<void>((resolve) => { release = resolve; });
  let arrived!: () => void;
  const arrivedP = new Promise<void>((resolve) => { arrived = resolve; });
  let first = true;
  const base = await startBase(dataFile, (req) => {
    if (req.method === 'PATCH' && first) {
      first = false;
      arrived();
      void gate.then(() => undefined);
      req.pause();
      void gate.then(() => req.resume());
    }
    return false;
  });
  t.after(async () => { await base.close(); });

  const store = new TaskStore(base.url);
  await store.load();
  const pending = store.edit(1, { notes: 'optimistic note' });
  await arrivedP;
  assert.equal(store.tasks()[0].notes, 'optimistic note');
  release();
  await pending;
  assert.equal(store.tasks()[0].notes, 'optimistic note');
});

test('frontend: same-task ordering and refresh consistency', async (t) => {
  const dataFile = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'task05-')), 'tasks.json');
  const seed = await startBase(dataFile);
  t.after(async () => { await seed.close(); });
  assert.equal((await request('POST', `${seed.url}/api/tasks`, { title: 'Ordering task' })).status, 201);

  let patches = 0;
  let releaseFirst!: () => void;
  const firstGate = new Promise<void>((resolve) => { releaseFirst = resolve; });
  let firstArrived!: () => void;
  const firstArrivedP = new Promise<void>((resolve) => { firstArrived = resolve; });
  const base = await startBase(dataFile, (req) => {
    if (req.method === 'PATCH' && ++patches === 1) {
      req.pause();
      firstArrived();
      void firstGate.then(() => req.resume());
    }
    return false;
  });
  t.after(async () => { await base.close(); });

  const store = new TaskStore(base.url);
  await store.load();
  const firstP = store.edit(1, { notes: 'first edit' });
  await firstArrivedP;
  const secondP = store.edit(1, { notes: 'second edit' });
  await new Promise((r) => setTimeout(r, 25));
  releaseFirst();
  await Promise.all([firstP, secondP]);
  assert.equal(store.tasks()[0].notes, 'second edit');

  const restarted = await startBase(dataFile);
  t.after(async () => { await restarted.close(); });
  const refreshed = new TaskStore(restarted.url);
  await refreshed.load();
  assert.equal(refreshed.tasks()[0].notes, 'second edit');
  assert.equal(refreshed.tasks()[0].version, 3);
});
