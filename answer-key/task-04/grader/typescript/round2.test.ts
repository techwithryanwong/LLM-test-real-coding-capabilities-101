import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createApp } from '../src/app.ts';
import { Catalog, defaultCatalog, type Item } from '../src/catalog.ts';

async function startApp(dataFile: string, catalog: Catalog): Promise<{ url: string; close: () => Promise<void> }> {
  const server = http.createServer(createApp(dataFile, catalog));
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address() as { port: number };
  return {
    url: `http://127.0.0.1:${port}`,
    close: () => new Promise<void>((resolve, reject) => server.close((err) => (err ? reject(err) : resolve()))),
  };
}

async function req(method: string, url: string, user?: string): Promise<{ status: number; text: string }> {
  const headers: Record<string, string> = {};
  if (user !== undefined) headers['x-user-id'] = user;
  const res = await fetch(url, { method, headers });
  return { status: res.status, text: await res.text() };
}

async function favorites(base: string, user: string): Promise<{ items: Item[]; ids: string[]; text: string }> {
  const { status, text } = await req('GET', `${base}/api/favorites`, user);
  assert.equal(status, 200, `GET favorites for ${user}: body ${text}`);
  const items = JSON.parse(text) as Item[];
  return { items, ids: items.map((i) => i.id), text };
}

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

test('grader round 2: remove, newest-first ordering, isolation, restart', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'task04-r2a-'));
  const dataFile = path.join(dir, 'nested', 'state', 'favorites.json');
  const s1 = await startApp(dataFile, new Catalog(defaultCatalog()));
  t.after(async () => { await s1.close(); });

  assert.equal((await req('DELETE', `${s1.url}/api/favorites/sku-1`)).status, 401);

  for (const id of ['sku-1', 'sku-2', 'sku-6']) {
    const res = await req('POST', `${s1.url}/api/favorites/${id}`, 'alice');
    assert.equal(res.status, 201, `add ${id}: ${res.text}`);
    await sleep(12);
  }
  assert.equal((await req('POST', `${s1.url}/api/favorites/sku-2`, 'bob')).status, 201);

  assert.deepEqual((await favorites(s1.url, 'alice')).ids, ['sku-6', 'sku-2', 'sku-1']);

  const dup = await req('POST', `${s1.url}/api/favorites/sku-1`, 'alice');
  assert.ok(dup.status >= 200 && dup.status < 300);
  assert.deepEqual((await favorites(s1.url, 'alice')).ids, ['sku-6', 'sku-2', 'sku-1'], 'duplicate POST must not reorder');

  assert.equal((await req('DELETE', `${s1.url}/api/favorites/sku-2`, 'alice')).status, 204);
  assert.equal((await req('DELETE', `${s1.url}/api/favorites/sku-2`, 'alice')).status, 204);
  assert.equal((await req('DELETE', `${s1.url}/api/favorites/sku-3`, 'alice')).status, 204);
  assert.deepEqual((await favorites(s1.url, 'alice')).ids, ['sku-6', 'sku-1']);
  assert.deepEqual((await favorites(s1.url, 'bob')).ids, ['sku-2'], 'bob must be unaffected by alice delete');

  assert.equal((await req('DELETE', `${s1.url}/api/favorites/sku-1`, 'alice')).status, 204);
  await sleep(12);
  assert.equal((await req('POST', `${s1.url}/api/favorites/sku-1`, 'alice')).status, 201);
  assert.deepEqual((await favorites(s1.url, 'alice')).ids, ['sku-1', 'sku-6'], 're-added favorite becomes newest');

  const s2 = await startApp(dataFile, new Catalog(defaultCatalog()));
  t.after(async () => { await s2.close(); });
  assert.deepEqual((await favorites(s2.url, 'alice')).ids, ['sku-1', 'sku-6']);
  assert.deepEqual((await favorites(s2.url, 'bob')).ids, ['sku-2']);
});

test('grader round 2: archived items rejected on add but kept in existing favorites', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'task04-r2b-'));
  const dataFile = path.join(dir, 'favorites.json');
  const catalog = new Catalog(defaultCatalog()); // sku-4 archived by default
  const s1 = await startApp(dataFile, catalog);
  t.after(async () => { await s1.close(); });

  assert.equal((await req('POST', `${s1.url}/api/favorites/sku-4`, 'alice')).status, 409);
  const empty = await favorites(s1.url, 'alice');
  assert.equal(empty.items.length, 0);
  assert.equal(empty.text.trim(), '[]');

  assert.equal((await req('POST', `${s1.url}/api/favorites/sku-5`, 'alice')).status, 201);
  assert.equal(catalog.setArchived('sku-5', true), true);
  const archived = await favorites(s1.url, 'alice');
  assert.equal(archived.items.length, 1);
  assert.equal(archived.items[0].id, 'sku-5');
  assert.equal(archived.items[0].archived, true);

  assert.equal((await req('POST', `${s1.url}/api/favorites/sku-5`, 'bob')).status, 409);
  const bob = await favorites(s1.url, 'bob');
  assert.equal(bob.items.length, 0);
  assert.equal(bob.text.trim(), '[]');

  const catalog2 = new Catalog(defaultCatalog());
  catalog2.setArchived('sku-5', true);
  const s2 = await startApp(dataFile, catalog2);
  t.after(async () => { await s2.close(); });
  const afterRestart = await favorites(s2.url, 'alice');
  assert.equal(afterRestart.items.length, 1);
  assert.equal(afterRestart.items[0].id, 'sku-5');
  assert.equal(afterRestart.items[0].archived, true);

  assert.equal((await req('DELETE', `${s2.url}/api/favorites/sku-5`, 'alice')).status, 204);
  assert.equal((await req('POST', `${s2.url}/api/favorites/sku-5`, 'alice')).status, 409);
});

test('grader round 2: pagination defaults, limits, offsets, invalid values', async (t) => {
  const items: Item[] = Array.from({ length: 25 }, (_, i) => ({
    id: `item-${String(i).padStart(2, '0')}`,
    name: `Item ${String(i).padStart(2, '0')}`,
    priceCents: 100 + i,
    archived: false,
  }));
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'task04-r2c-'));
  const s = await startApp(path.join(dir, 'favorites.json'), new Catalog(items));
  t.after(async () => { await s.close(); });

  for (const item of items) {
    const res = await req('POST', `${s.url}/api/favorites/${item.id}`, 'pager');
    assert.equal(res.status, 201, `add ${item.id}: ${res.text}`);
    await sleep(3);
  }

  const firstPage = await favorites(s.url, 'pager');
  assert.equal(firstPage.items.length, 20);
  assert.equal(firstPage.items[0].id, 'item-24');
  assert.equal(firstPage.items[19].id, 'item-05');

  const page = await req('GET', `${s.url}/api/favorites?limit=5&offset=2`, 'pager');
  assert.equal(page.status, 200);
  assert.deepEqual((JSON.parse(page.text) as Item[]).map((i) => i.id), ['item-22', 'item-21', 'item-20', 'item-19', 'item-18']);

  const tail = await req('GET', `${s.url}/api/favorites?limit=100&offset=23`, 'pager');
  assert.equal(tail.status, 200);
  assert.deepEqual((JSON.parse(tail.text) as Item[]).map((i) => i.id), ['item-01', 'item-00']);

  const past = await req('GET', `${s.url}/api/favorites?offset=30`, 'pager');
  assert.equal(past.status, 200);
  assert.equal(past.text.trim(), '[]');

  for (const query of ['limit=0', 'limit=101', 'limit=-1', 'limit=abc', 'limit=', 'limit=1.5', 'offset=-1', 'offset=abc', 'offset=']) {
    const res = await req('GET', `${s.url}/api/favorites?${query}`, 'pager');
    assert.equal(res.status, 400, `GET favorites?${query} should be 400, got ${res.status} ${res.text}`);
  }
});

test('grader round 2: concurrent favorites are not lost and survive restart', async (t) => {
  const items: Item[] = Array.from({ length: 12 }, (_, i) => ({
    id: `conc-${String(i).padStart(2, '0')}`,
    name: `Concurrent ${String(i).padStart(2, '0')}`,
    priceCents: 1000 + i,
    archived: false,
  }));
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'task04-r2d-'));
  const dataFile = path.join(dir, 'favorites.json');
  const s1 = await startApp(dataFile, new Catalog(items));
  t.after(async () => { await s1.close(); });

  const results = await Promise.all(
    items.map((item) => req('POST', `${s1.url}/api/favorites/${item.id}`, 'concurrent-user')),
  );
  for (const [i, res] of results.entries()) {
    assert.equal(res.status, 201, `concurrent POST ${items[i].id}: ${res.status} ${res.text}`);
  }

  const expectedIds = items.map((i) => i.id).sort();
  const after = await favorites(s1.url, 'concurrent-user');
  assert.equal(after.items.length, 12);
  assert.deepEqual([...after.ids].sort(), expectedIds);

  const s2 = await startApp(dataFile, new Catalog(items));
  t.after(async () => { await s2.close(); });
  const restarted = await favorites(s2.url, 'concurrent-user');
  assert.equal(restarted.items.length, 12);
  assert.deepEqual([...restarted.ids].sort(), expectedIds);
});
