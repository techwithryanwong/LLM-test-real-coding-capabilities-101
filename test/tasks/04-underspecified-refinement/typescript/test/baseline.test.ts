import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createApp } from '../src/app.ts';

async function listen(handler: (req: http.IncomingMessage, res: http.ServerResponse) => void): Promise<{ url: string; close: () => Promise<void> }> {
  const server = http.createServer(handler);
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const addr = server.address() as { port: number };
  return {
    url: `http://127.0.0.1:${addr.port}`,
    close: () => new Promise<void>((resolve, reject) => server.close((err) => (err ? reject(err) : resolve()))),
  };
}

test('baseline: health and catalog work', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'task04-'));
  const srv = await listen(createApp(path.join(dir, 'not-created-yet.json')));
  try {
    const health = await fetch(`${srv.url}/health`);
    assert.equal(health.status, 200);

    const itemsRes = await fetch(`${srv.url}/api/items`);
    assert.equal(itemsRes.status, 200);
    const items = (await itemsRes.json()) as Array<{ id: string; archived: boolean }>;
    assert.equal(items.length, 6);
    assert.equal(items[3].id, 'sku-4');
    assert.equal(items[3].archived, true);
  } finally {
    await srv.close();
  }
});
