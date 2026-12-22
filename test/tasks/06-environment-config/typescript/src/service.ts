import { retry } from '@acme/retry';
import type { Config } from './config.ts';

export interface NoteStore {
  save(note: string): Promise<void>;
}

export class NotesService {
  private readonly config: Config;
  private readonly store: NoteStore;

  constructor(config: Config, store: NoteStore) {
    this.config = config;
    this.store = store;
  }

  /** Attempts to save the note up to 3 total attempts with exponential backoff. */
  async save(note: string, signal?: AbortSignal): Promise<void> {
    if (!this.store) throw new Error('notes: nil store');
    await retry(
      { maxAttempts: 3, baseDelayMs: this.config.retryBaseMs, signal },
      () => this.store.save(note),
    );
  }
}
