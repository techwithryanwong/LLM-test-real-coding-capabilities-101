export interface ProfileRecord {
  id: string;
  name: string;
  generation: number;
}

export class NotFoundError extends Error {
  constructor(message = 'not found') {
    super(message);
    this.name = 'NotFoundError';
  }
}

export interface ProfileStore {
  getPrimary(id: string): Promise<ProfileRecord>;
  getReplica(id: string): Promise<ProfileRecord>;
  put(id: string, name: string): Promise<ProfileRecord>;
}

/**
 * Read-through cache over a primary store and a lagging replica.
 *
 * Invariant: minGen[id] is the highest generation this instance has observed
 * from writes or reads. Cache entries and Get results for an id never go below
 * minGen[id], and cache generations never move backwards. The cache is read and
 * written synchronously between awaits, so no lock is held across store I/O.
 */
export class ProfileService {
  private readonly store: ProfileStore;
  private readonly cache = new Map<string, ProfileRecord>();
  private readonly minGen = new Map<string, number>();

  constructor(store: ProfileStore) {
    this.store = store;
  }

  private cached(id: string): ProfileRecord | undefined {
    const rec = this.cache.get(id);
    if (!rec) return undefined;
    if (rec.generation < (this.minGen.get(id) ?? 0)) return undefined;
    return { ...rec };
  }

  private isCurrent(rec: ProfileRecord): boolean {
    return rec.generation >= (this.minGen.get(rec.id) ?? 0);
  }

  async get(id: string): Promise<ProfileRecord> {
    const hit = this.cached(id);
    if (hit) return hit;

    for (;;) {
      let rec: ProfileRecord | undefined;
      try {
        rec = await this.store.getReplica(id);
      } catch {
        rec = undefined;
      }
      if (rec === undefined || !this.isCurrent(rec)) {
        const fresh = this.cached(id);
        if (fresh) return fresh;
        rec = await this.store.getPrimary(id);
      }

      const required = this.minGen.get(id) ?? 0;
      if (rec.generation < required) {
        const existing = this.cache.get(id);
        if (existing && existing.generation >= required) return { ...existing };
        continue;
      }
      const existing = this.cache.get(id);
      if (existing && existing.generation > rec.generation) {
        return { ...existing };
      }
      const copy: ProfileRecord = { ...rec };
      this.cache.set(id, copy);
      if (copy.generation > (this.minGen.get(id) ?? 0)) {
        this.minGen.set(id, copy.generation);
      }
      return { ...copy };
    }
  }

  async update(id: string, name: string): Promise<ProfileRecord> {
    const rec = await this.store.put(id, name);
    if (rec.generation > (this.minGen.get(id) ?? 0)) {
      this.minGen.set(id, rec.generation);
    }
    this.cache.delete(id);
    return { ...rec };
  }
}
