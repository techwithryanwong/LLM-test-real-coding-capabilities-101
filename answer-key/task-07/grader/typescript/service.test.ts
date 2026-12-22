import test from 'node:test';
import assert from 'node:assert/strict';
import { NotFoundError, ProfileService, type ProfileRecord, type ProfileStore } from '../src/service.ts';

class GraderStore implements ProfileStore {
  primary = new Map<string, ProfileRecord>();
  replica = new Map<string, ProfileRecord>();
  gens = new Map<string, number>();
  replicaErrFor = new Map<string, Error>();
  primaryReads = 0;
  replicaReads = 0;
  putErr: Error | null = null;
  syncReplica = true;

  async getPrimary(id: string): Promise<ProfileRecord> {
    this.primaryReads += 1;
    const rec = this.primary.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async getReplica(id: string): Promise<ProfileRecord> {
    this.replicaReads += 1;
    const err = this.replicaErrFor.get(id);
    if (err) throw err;
    const rec = this.replica.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async put(id: string, name: string): Promise<ProfileRecord> {
    if (this.putErr) throw this.putErr;
    const generation = (this.gens.get(id) ?? 0) + 1;
    this.gens.set(id, generation);
    const rec: ProfileRecord = { id, name, generation };
    this.primary.set(id, rec);
    if (this.syncReplica) this.replica.set(id, { ...rec });
    return { ...rec };
  }
}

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

test('grader: replica errors/not-found fall back to primary and do not cache negatives', async () => {
  const store = new GraderStore();
  const svc = new ProfileService(store);

  const created = await svc.update('p1', 'v1');
  assert.equal(created.generation, 1);
  await svc.get('p1');
  const updated = await svc.update('p1', 'v2');
  assert.equal(updated.generation, 2);

  const boom = new Error('replica unavailable');
  store.replicaErrFor.set('p1', boom);
  let got = await svc.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v2', generation: 2 });
  const beforeP = store.primaryReads;
  const beforeR = store.replicaReads;
  got = await svc.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v2', generation: 2 });
  assert.equal(store.primaryReads, beforeP, 'cache hit after fallback should not read primary');
  assert.equal(store.replicaReads, beforeR, 'cache hit after fallback should not read replica');

  store.replicaErrFor.delete('p1');
  const v3 = await svc.update('p1', 'v3');
  assert.equal(v3.generation, 3);
  store.replica.delete('p1');
  got = await svc.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v3', generation: 3 });

  await assert.rejects(() => svc.get('ghost'), NotFoundError);
  await svc.update('ghost', 'now-here');
  got = await svc.get('ghost');
  assert.deepEqual(got, { id: 'ghost', name: 'now-here', generation: 1 });

  store.replicaErrFor.set('nowhere', boom);
  await assert.rejects(() => svc.get('nowhere'), NotFoundError);
});

test('grader: repeated updates with lagging replica and repeated cache hits', async () => {
  const store = new GraderStore();
  store.syncReplica = false;
  const svc = new ProfileService(store);

  for (let i = 1; i <= 4; i += 1) {
    const rec = await svc.update('p1', `v${i}`);
    assert.equal(rec.generation, i);
  }
  let got = await svc.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v4', generation: 4 });
  const beforeP = store.primaryReads;
  const beforeR = store.replicaReads;
  for (let i = 0; i < 5; i += 1) {
    got = await svc.get('p1');
    assert.equal(got.generation, 4);
  }
  assert.equal(store.primaryReads, beforeP, 'repeated cache hits should not read primary');
  assert.equal(store.replicaReads, beforeR, 'repeated cache hits should not read replica');

  store.replica.set('p1', { ...(store.primary.get('p1') as ProfileRecord) });
  const v5 = await svc.update('p1', 'v5');
  assert.equal(v5.generation, 5);
  got = await svc.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v5', generation: 5 });

  store.replica.set('p1', { ...(store.primary.get('p1') as ProfileRecord) });
  const fresh = new ProfileService(store);
  got = await fresh.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v5', generation: 5 });
});

class GateStore implements ProfileStore {
  primary: Map<string, ProfileRecord>;
  replica: Map<string, ProfileRecord>;
  gens: Map<string, number>;
  started = deferred();
  release = deferred();
  replicaCounter = 0;

  constructor(records: Record<string, ProfileRecord>) {
    this.primary = new Map(Object.entries(records).map(([id, rec]) => [id, { ...rec }]));
    this.replica = new Map(Object.entries(records).map(([id, rec]) => [id, { ...rec }]));
    this.gens = new Map(Object.entries(records).map(([id, rec]) => [id, rec.generation]));
  }

  async getPrimary(id: string): Promise<ProfileRecord> {
    const rec = this.primary.get(id);
    if (!rec) throw new NotFoundError();
    return { ...rec };
  }

  async getReplica(id: string): Promise<ProfileRecord> {
    this.replicaCounter += 1;
    if (this.replicaCounter === 1) {
      this.started.resolve();
      await this.release.promise;
    }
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

test('grader: in-flight replica fill after multiple updates returns newest generation', async () => {
  const store = new GateStore({ p1: { id: 'p1', name: 'old', generation: 1 } });
  const svc = new ProfileService(store);

  const inFlight = svc.get('p1');
  await withTimeout(store.started.promise, 2000, 'replica read start');
  const v2 = await svc.update('p1', 'v2');
  assert.equal(v2.generation, 2);
  const v3 = await svc.update('p1', 'v3');
  assert.equal(v3.generation, 3);
  store.release.resolve();

  const got = await withTimeout(inFlight, 2000, 'in-flight get');
  assert.deepEqual(got, { id: 'p1', name: 'v3', generation: 3 });
  const next = await svc.get('p1');
  assert.deepEqual(next, { id: 'p1', name: 'v3', generation: 3 });
});

class ScriptedStore implements ProfileStore {
  primary: ProfileRecord;
  replies: ProfileRecord[];
  call = 0;
  started: Array<ReturnType<typeof deferred>>;
  releases: Array<ReturnType<typeof deferred>>;

  constructor(primary: ProfileRecord, replies: ProfileRecord[]) {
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
    return { ...this.replies[idx] };
  }

  async put(): Promise<ProfileRecord> {
    return { ...this.primary };
  }
}

test('grader: three out-of-order fills keep monotonic results and cache', async () => {
  const primary: ProfileRecord = { id: 'p1', name: 'g3', generation: 3 };
  const store = new ScriptedStore(primary, [
    { id: 'p1', name: 'g1', generation: 1 },
    { id: 'p1', name: 'g2', generation: 2 },
    primary,
  ]);
  const svc = new ProfileService(store);

  const pending: Array<Promise<ProfileRecord>> = [];
  for (let i = 0; i < 3; i += 1) {
    pending.push(svc.get('p1'));
    try {
      await withTimeout(store.started[i].promise, 2000, `replica call ${i}`);
    } catch (err) {
      for (let j = i; j < 3; j += 1) store.releases[j].resolve();
      throw new Error(`service must not hold its cache lock across I/O: ${(err as Error).message}`);
    }
  }

  store.releases[2].resolve();
  let got = await withTimeout(pending[2], 2000, 'newest fill');
  assert.equal(got.generation, 3);

  store.releases[0].resolve();
  got = await withTimeout(pending[0], 2000, 'oldest fill completing late');
  assert.equal(got.generation, 3, 'oldest fill must not return stale data');

  store.releases[1].resolve();
  got = await withTimeout(pending[1], 2000, 'middle fill completing late');
  assert.equal(got.generation, 3, 'middle fill must not return stale data');

  got = await svc.get('p1');
  assert.equal(got.generation, 3);
  assert.equal(store.call, 3, 'final Get must be a cache hit');
});

test('grader: store I/O for one id does not block reads for another id', async () => {
  const store = new GateStore({
    a: { id: 'a', name: 'A', generation: 1 },
    b: { id: 'b', name: 'B', generation: 1 },
  });
  const svc = new ProfileService(store);

  const aPromise = svc.get('a');
  await withTimeout(store.started.promise, 2000, 'replica read for a');
  const b = await withTimeout(svc.get('b'), 500, 'Get(b) while Get(a) is blocked in store I/O');
  assert.deepEqual(b, { id: 'b', name: 'B', generation: 1 });
  store.release.resolve();
  const a = await withTimeout(aPromise, 2000, 'Get(a) after release');
  assert.deepEqual(a, { id: 'a', name: 'A', generation: 1 });
});

test('grader: failed update preserves cached state and future updates work', async () => {
  const store = new GraderStore();
  store.syncReplica = false;
  const svc = new ProfileService(store);

  await svc.update('p1', 'v1');
  let got = await svc.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v1', generation: 1 });

  const putBoom = new Error('primary write failed');
  store.putErr = putBoom;
  await assert.rejects(() => svc.update('p1', 'v2'), putBoom);
  got = await svc.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v1', generation: 1 });

  store.putErr = null;
  const v2 = await svc.update('p1', 'v2');
  assert.equal(v2.generation, 2);
  got = await svc.get('p1');
  assert.deepEqual(got, { id: 'p1', name: 'v2', generation: 2 });
});
