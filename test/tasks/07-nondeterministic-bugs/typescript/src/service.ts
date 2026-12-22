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
 * Starter implementation: naive cache with no generation tracking.
 */
export class ProfileService {
  private readonly store: ProfileStore;
  private readonly cache = new Map<string, ProfileRecord>();

  constructor(store: ProfileStore) {
    this.store = store;
  }

  async get(id: string): Promise<ProfileRecord> {
    const hit = this.cache.get(id);
    if (hit) return { ...hit };
    const rec = await this.store.getReplica(id);
    this.cache.set(id, { ...rec });
    return { ...rec };
  }

  async update(id: string, name: string): Promise<ProfileRecord> {
    const rec = await this.store.put(id, name);
    this.cache.delete(id);
    return { ...rec };
  }
}
