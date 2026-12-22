import test from 'node:test';
import assert from 'node:assert/strict';
import { NotesService } from '../src/service.ts';

class GraderStore {
  attempts = 0;
  saved: string[] = [];
  failures: number;
  onCall: (() => void) | null = null;
  constructor(failures: number) {
    this.failures = failures;
  }
  async save(note: string): Promise<void> {
    this.attempts += 1;
    if (this.onCall) this.onCall();
    if (this.attempts <= this.failures) throw new Error('transient');
    this.saved.push(note);
  }
}

test('grader service: exponential backoff timing and success', async () => {
  const store = new GraderStore(2);
  const svc = new NotesService({ addr: ':0', dataFile: 'unused', retryBaseMs: 15 }, store);
  const start = Date.now();
  await svc.save('hello');
  const elapsed = Date.now() - start;
  assert.equal(store.attempts, 3);
  assert.deepEqual(store.saved, ['hello']);
  assert.ok(elapsed >= 40, `elapsed ${elapsed}ms, want at least ~45ms of backoff`);
  assert.ok(elapsed < 2000, `elapsed ${elapsed}ms unexpectedly long`);
});

test('grader service: exhaustion returns last error after 3 attempts', async () => {
  const store = new GraderStore(99);
  const svc = new NotesService({ addr: ':0', dataFile: 'unused', retryBaseMs: 10 }, store);
  const start = Date.now();
  await assert.rejects(() => svc.save('never'), /transient/);
  const elapsed = Date.now() - start;
  assert.equal(store.attempts, 3);
  assert.ok(elapsed >= 25, `elapsed ${elapsed}ms, want at least ~30ms of backoff`);
  assert.deepEqual(store.saved, []);
});

test('grader service: AbortSignal cancels during backoff promptly', async () => {
  const controller = new AbortController();
  const store = new GraderStore(99);
  store.onCall = () => controller.abort();
  const svc = new NotesService({ addr: ':0', dataFile: 'unused', retryBaseMs: 1500 }, store);
  const start = Date.now();
  await assert.rejects(() => svc.save('never', controller.signal));
  const elapsed = Date.now() - start;
  assert.ok(elapsed < 400, `cancellation took ${elapsed}ms; should not wait for 1.5s backoff`);
  assert.equal(store.attempts, 1);
});
