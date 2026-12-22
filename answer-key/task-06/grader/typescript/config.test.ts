import test from 'node:test';
import assert from 'node:assert/strict';
import { loadConfig } from '../src/config.ts';

test('grader config: defaults and trimmed numeric', () => {
  assert.deepEqual(loadConfig({}), { addr: ':8080', dataFile: './data/notes.json', retryBaseMs: 200 });
  const cfg = loadConfig({ NOTES_RETRY_BASE_MS: ' 25 ' });
  assert.equal(cfg.retryBaseMs, 25);
});

test('grader config: NOTES_ wins, legacy fallback, empty treated unset', () => {
  const both = loadConfig({
    NOTES_ADDR: 'new:1111',
    ADDR: 'old:2222',
    NOTES_DATA_FILE: '/new/notes.json',
    NOTES_FILE: '/old/notes.json',
    NOTES_RETRY_BASE_MS: '11',
    RETRY_BASE_MS: '99',
  });
  assert.deepEqual(both, { addr: 'new:1111', dataFile: '/new/notes.json', retryBaseMs: 11 });

  const legacy = loadConfig({ ADDR: 'legacy:3333', NOTES_FILE: '/legacy/notes.json', RETRY_BASE_MS: '44' });
  assert.deepEqual(legacy, { addr: 'legacy:3333', dataFile: '/legacy/notes.json', retryBaseMs: 44 });

  const mixed = loadConfig({
    NOTES_ADDR: '',
    ADDR: 'fallback:4444',
    NOTES_DATA_FILE: '   ',
    NOTES_FILE: '/fallback/notes.json',
    RETRY_BASE_MS: '33',
  });
  assert.deepEqual(mixed, { addr: 'fallback:4444', dataFile: '/fallback/notes.json', retryBaseMs: 33 });
});

test('grader config: rejects invalid numeric values, whitespace-only falls back', () => {
  for (const raw of ['abc', '0', '-5', '1.5', '12x']) {
    assert.throws(() => loadConfig({ NOTES_RETRY_BASE_MS: raw }), `NOTES_RETRY_BASE_MS=${raw} should throw`);
  }
  assert.throws(() => loadConfig({ RETRY_BASE_MS: '-1' }), 'invalid legacy value should throw');
  assert.equal(loadConfig({ NOTES_RETRY_BASE_MS: ' ' }).retryBaseMs, 200);
});
