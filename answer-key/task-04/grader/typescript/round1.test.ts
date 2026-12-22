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

async function favorites(base: string, user: string): Promise<{ items: Item[]; text: string }> {
  const { status, text } = await req('GET', `${base}/api/favorites`, user);
  assert.equal(status, 200, `GET favorites for ${user}: body ${text}`);
  return { items: JSON.parse(text) as Item[], text };
}

test('grader round 1: auth, isolation, item validation, and persistence', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'task04-r1-'));
  const dataFile = path.join(dir, 'nested', 'state', 'favorites.json');
  const s1 = await startApp(dataFile, new Catalog(defaultCatalog()));
  t.after(async () => { await s1.close(); });

  assert.equal((await req('GET', `${s1.url}/api/favorites`)).status, 401);
  assert.equal((await req('POST', `${s1.url}/api/favorites/sku-1`)).status, 401);

  const first = await req('POST', `${s1.url}/api/favorites/sku-1`, 'alice');
  assert.equal(first.status, 201, `first add body: ${first.text}`);
  const dup = await req('POST', `${s1.url}/api/favorites/sku-1`, 'alice');
  assert.ok(dup.status >= 200 && dup.status < 300, `duplicate POST status ${dup.status}`);

  const alice1 = await favorites(s1.url, 'alice');
  assert.equal(alice1.items.length, 1);
  assert.equal(alice1.items[0].id, 'sku-1');
  assert.equal(alice1.items[0].name, 'Mechanical Keyboard');
  assert.equal(alice1.items[0].priceCents, 12900);
  assert.equal(alice1.items[0].archived, false);
  assert.ok(alice1.text.includes('"archived"'), 'favorite JSON must include archived field');

  assert.equal((await req('POST', `${s1.url}/api/favorites/sku-404`, 'alice')).status, 404);
  assert.equal((await favorites(s1.url, 'alice')).items.length, 1);

  assert.equal((await req('POST', `${s1.url}/api/favorites/sku-2`, 'bob')).status, 201);
  const bob1 = await favorites(s1.url, 'bob');
  assert.deepEqual(bob1.items.map((i) => i.id), ['sku-2']);
  const alice2 = await favorites(s1.url, 'alice');
  assert.deepEqual(alice2.items.map((i) => i.id), ['sku-1']);

  const s2 = await startApp(dataFile, new Catalog(defaultCatalog()));
  t.after(async () => { await s2.close(); });
  assert.deepEqual((await favorites(s2.url, 'alice')).items.map((i) => i.id), ['sku-1']);
  assert.deepEqual((await favorites(s2.url, 'bob')).items.map((i) => i.id), ['sku-2']);
  assert.equal((await req('GET', `${s2.url}/api/items`)).status, 200);
  assert.equal((await req('GET', `${s2.url}/health`)).status, 200);
});
