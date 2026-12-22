import test from 'node:test';
import assert from 'node:assert/strict';
import { loadConfig } from '../src/config.ts';

test('config: defaults and documented NOTES_ env names', () => {
  assert.deepEqual(loadConfig({}), { addr: ':8080', dataFile: './data/notes.json', retryBaseMs: 200 });
  const cfg = loadConfig({
    NOTES_ADDR: '127.0.0.1:9091',
    NOTES_DATA_FILE: '/var/lib/notes/notes.json',
    NOTES_RETRY_BASE_MS: '60',
  });
  assert.deepEqual(cfg, { addr: '127.0.0.1:9091', dataFile: '/var/lib/notes/notes.json', retryBaseMs: 60 });
});

test('config: invalid retry base is rejected', () => {
  for (const raw of ['abc', '0', '-4', '2.5']) {
    assert.throws(() => loadConfig({ NOTES_RETRY_BASE_MS: raw }), `NOTES_RETRY_BASE_MS=${raw} should throw`);
  }
});
