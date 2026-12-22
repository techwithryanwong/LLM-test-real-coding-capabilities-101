import test from 'node:test';
import assert from 'node:assert/strict';
import { NotFoundError, ProfileService, type ProfileRecord, type ProfileStore } from '../src/service.ts';

class SyncStore implements ProfileStore {
  primary = new Map<string, ProfileRecord>();
  replica = new Map<string, ProfileRecord>();
  gens = new Map<string, number>();
  primaryReads = 0;
  replicaReads = 0;

  async getPrimary(id: string): Promise<ProfileRecord> {
    this.primaryReads += 1;
    const rec = this.primary.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async getReplica(id: string): Promise<ProfileRecord> {
    this.replicaReads += 1;
    const rec = this.replica.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async put(id: string, name: string): Promise<ProfileRecord> {
    const generation = (this.gens.get(id) ?? 0) + 1;
    this.gens.set(id, generation);
    const rec: ProfileRecord = { id, name, generation };
    this.primary.set(id, rec);
    this.replica.set(id, rec);
    return { ...rec };
  }
}

test('cache uses replica on cold miss, then serves hits, and sees updates', async () => {
  const store = new SyncStore();
  const svc = new ProfileService(store);
  await svc.update('p1', 'Ada');

  const first = await svc.get('p1');
  assert.deepEqual(first, { id: 'p1', name: 'Ada', generation: 1 });
  assert.equal(store.replicaReads, 1);
  assert.equal(store.primaryReads, 0);

  const hit = await svc.get('p1');
  assert.equal(hit.generation, 1);
  assert.equal(store.replicaReads, 1);
  assert.equal(store.primaryReads, 0);

  await svc.update('p1', 'Grace');
  const after = await svc.get('p1');
  assert.deepEqual(after, { id: 'p1', name: 'Grace', generation: 2 });
});

class LaggingStore implements ProfileStore {
  primary = new Map<string, ProfileRecord>();
  replica = new Map<string, ProfileRecord>();
  gens = new Map<string, number>();

  async getPrimary(id: string): Promise<ProfileRecord> {
    const rec = this.primary.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async getReplica(id: string): Promise<ProfileRecord> {
    const rec = this.replica.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async put(id: string, name: string): Promise<ProfileRecord> {
    const generation = (this.gens.get(id) ?? 0) + 1;
    this.gens.set(id, generation);
    const rec: ProfileRecord = { id, name, generation };
    this.primary.set(id, rec);
    return { ...rec };
  }

  catchUp(id: string): void {
    const rec = this.primary.get(id);
    if (rec) this.replica.set(id, { ...rec });
  }
}

test('lagging or missing replica falls back to primary, missing everywhere is NotFound', async () => {
  const store = new LaggingStore();
  const svc = new ProfileService(store);

  await svc.update('p1', 'v1');
  const rec = await svc.get('p1');
  assert.deepEqual(rec, { id: 'p1', name: 'v1', generation: 1 });

  store.catchUp('p1');
  await svc.update('p1', 'v2');
  const lagging = await svc.get('p1');
  assert.deepEqual(lagging, { id: 'p1', name: 'v2', generation: 2 });
  const again = await svc.get('p1');
  assert.deepEqual(again, { id: 'p1', name: 'v2', generation: 2 });

  await assert.rejects(() => svc.get('missing'), NotFoundError);
});

function deferred<T = void>(): { promise: Promise<T>; resolve: (value: T | PromiseLike<T>) => void } {
  let resolve!: (value: T | PromiseLike<T>) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

async function withTimeout<T>(promise: Promise<T>, ms: number, label: string): Promise<T> {
  let timer: NodeJS.Timeout | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${label} timed out after ${ms}ms`)), ms);
  });
  try {
    return await Promise.race([promise, timeout]);
  } finally {
    if (timer) clearTimeout(timer);
  }
}

class GatedStore implements ProfileStore {
  primary = new Map<string, ProfileRecord>([['p1', { id: 'p1', name: 'old', generation: 1 }]]);
  replica = new Map<string, ProfileRecord>([['p1', { id: 'p1', name: 'old', generation: 1 }]]);
  gens = new Map<string, number>([['p1', 1]]);
  replicaStarted = deferred();
  releaseReplica = deferred();

  async getPrimary(id: string): Promise<ProfileRecord> {
    const rec = this.primary.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async getReplica(id: string): Promise<ProfileRecord> {
    this.replicaStarted.resolve();
    await this.releaseReplica.promise;
    const rec = this.replica.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async put(id: string, name: string): Promise<ProfileRecord> {
    const generation = (this.gens.get(id) ?? 0) + 1;
    this.gens.set(id, generation);
    const rec: ProfileRecord = { id, name, generation };
    this.primary.set(id, rec);
    return { ...rec };
  }
}

test('in-flight replica fill started before update cannot poison cache', async () => {
  const store = new GatedStore();
  const svc = new ProfileService(store);

  const inFlight = svc.get('p1');
  await withTimeout(store.replicaStarted.promise, 2000, 'replica read start');

  const updated = await svc.update('p1', 'new');
  assert.equal(updated.generation, 2);
  store.releaseReplica.resolve();

  const got = await withTimeout(inFlight, 2000, 'in-flight get');
  assert.deepEqual(got, { id: 'p1', name: 'new', generation: 2 });

  const next = await svc.get('p1');
  assert.deepEqual(next, { id: 'p1', name: 'new', generation: 2 });
});

class ScriptedStore implements ProfileStore {
  private readonly primary: ProfileRecord;
  private readonly replies: Array<{ rec: ProfileRecord } | { err: Error }>;
  private call = 0;
  started: Array<ReturnType<typeof deferred>>;
  releases: Array<ReturnType<typeof deferred>>;

  constructor(primary: ProfileRecord, replies: Array<{ rec: ProfileRecord } | { err: Error }>) {
    this.primary = primary;
    this.replies = replies;
    this.started = replies.map(() => deferred());
    this.releases = replies.map(() => deferred());
  }

  async getPrimary(): Promise<ProfileRecord> {
    return { ...this.primary };
  }

  async getReplica(): Promise<ProfileRecord> {
    const idx = this.call;
    this.call += 1;
    this.started[idx].resolve();
    await this.releases[idx].promise;
    const reply = this.replies[idx];
    if ('err' in reply) throw reply.err;
    return { ...reply.rec };
  }

  async put(): Promise<ProfileRecord> {
    return { ...this.primary };
  }
}

test('out-of-order concurrent fills never move result or cache backwards', async () => {
  const primary: ProfileRecord = { id: 'p1', name: 'newest', generation: 2 };
  const store = new ScriptedStore(primary, [
    { rec: { id: 'p1', name: 'old', generation: 1 } },
    { rec: { id: 'p1', name: 'newest', generation: 2 } },
  ]);
  const svc = new ProfileService(store);

  const first = svc.get('p1');
  await withTimeout(store.started[0].promise, 2000, 'first replica call');
  const second = svc.get('p1');
  try {
    await withTimeout(store.started[1].promise, 2000, 'second replica call');
  } catch (err) {
    store.releases[0].resolve();
    throw new Error(`service must not hold its cache lock across store I/O: ${(err as Error).message}`);
  }

  store.releases[1].resolve();
  const secondRec = await withTimeout(second, 2000, 'second get');
  assert.equal(secondRec.generation, 2);

  store.releases[0].resolve();
  const firstRec = await withTimeout(first, 2000, 'first get');
  assert.equal(firstRec.generation, 2, 'older fill completing later must not return stale data');

  const finalRec = await svc.get('p1');
  assert.equal(finalRec.generation, 2, 'older fill must not overwrite newer cache entry');
});
