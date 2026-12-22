import test from 'node:test';
import assert from 'node:assert/strict';
import { NotesService } from '../src/service.ts';

class FlakyStore {
  attempts = 0;
  saved: string[] = [];
  private readonly failures: number;
  constructor(failures: number) {
    this.failures = failures;
  }
  async save(note: string): Promise<void> {
    this.attempts += 1;
    if (this.attempts <= this.failures) throw new Error('transient store error');
    this.saved.push(note);
  }
}

test('service: retries transient failures via vendored retry library', async () => {
  const store = new FlakyStore(2);
  const svc = new NotesService({ addr: ':0', dataFile: 'unused', retryBaseMs: 1 }, store);
  await svc.save('buy milk');
  assert.equal(store.attempts, 3);
  assert.deepEqual(store.saved, ['buy milk']);
});

test('service: gives up after three total attempts', async () => {
  const store = new FlakyStore(10);
  const svc = new NotesService({ addr: ':0', dataFile: 'unused', retryBaseMs: 1 }, store);
  await assert.rejects(() => svc.save('never'), /transient store error/);
  assert.equal(store.attempts, 3);
});
