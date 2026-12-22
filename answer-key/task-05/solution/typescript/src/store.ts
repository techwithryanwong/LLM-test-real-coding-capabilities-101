import type { Task, TaskPatch } from './model.ts';

/**
 * Frontend state store. Talks to the backend over HTTP and keeps local tasks
 * plus a last-error message for the UI.
 */
export class TaskStore {
  private readonly baseURL: string;
  private readonly fetchImpl: typeof fetch;
  private _tasks: Task[] = [];
  private _error: string | null = null;
  private readonly locks = new Map<number, Promise<void>>();

  constructor(baseURL: string, fetchImpl: typeof fetch = fetch) {
    this.baseURL = baseURL.replace(/\/+$/, '');
    this.fetchImpl = fetchImpl;
  }

  tasks(): Task[] {
    return this._tasks.map((task) => ({ ...task }));
  }

  error(): string | null {
    return this._error;
  }

  async load(): Promise<void> {
    let res: Response;
    try {
      res = await this.fetchImpl(`${this.baseURL}/api/tasks`);
    } catch (err) {
      this._error = 'failed to load tasks';
      throw err;
    }
    if (!res.ok) {
      this._error = 'failed to load tasks';
      throw new Error(`load tasks: HTTP ${res.status}`);
    }
    const tasks = (await res.json()) as Task[];
    this._tasks = tasks.map((task) => ({ ...task }));
    this._error = null;
  }

  /** Optimistically toggles done, rolling back if the PATCH fails. */
  async toggle(id: number): Promise<void> {
    await this.withTaskLock(id, async () => {
      const idx = this._tasks.findIndex((t) => t.id === id);
      if (idx === -1) {
        this._error = `task ${id} not found`;
        throw new Error(`task ${id} not found`);
      }
      const done = !this._tasks[idx].done;
      this._tasks[idx] = { ...this._tasks[idx], done };
      await this.sendPatch(id, { done });
    });
  }

  /** Optimistically edits a task, serializing mutations per task. */
  async edit(id: number, patch: TaskPatch): Promise<void> {
    await this.withTaskLock(id, async () => {
      const idx = this._tasks.findIndex((t) => t.id === id);
      if (idx === -1) {
        this._error = `task ${id} not found`;
        throw new Error(`task ${id} not found`);
      }
      const before = { ...this._tasks[idx] };
      const next: Task = { ...before };
      const body: TaskPatch = {};
      if (patch.title !== undefined) {
        next.title = patch.title.trim();
        body.title = patch.title;
      }
      if (patch.notes !== undefined) {
        next.notes = patch.notes;
        body.notes = patch.notes;
      }
      if (patch.done !== undefined) {
        next.done = patch.done;
        body.done = patch.done;
      }
      this._tasks[idx] = next;
      await this.sendPatch(id, body, before);
    });
  }

  private async withTaskLock<T>(id: number, fn: () => Promise<T>): Promise<T> {
    const prev = this.locks.get(id) ?? Promise.resolve();
    let release!: () => void;
    const current = new Promise<void>((resolve) => { release = resolve; });
    const tail = prev.then(() => current);
    this.locks.set(id, tail);
    await prev.catch(() => undefined);
    try {
      return await fn();
    } finally {
      release();
      if (this.locks.get(id) === tail) this.locks.delete(id);
    }
  }

  private async sendPatch(id: number, patch: TaskPatch, beforeOverride?: Task): Promise<void> {
    const currentTask = this._tasks.find((t) => t.id === id);
    const before = beforeOverride ?? (currentTask ? { ...currentTask } : undefined);
    const rollback = (message: string): void => {
      const current = this._tasks.findIndex((t) => t.id === id);
      if (current !== -1 && before) this._tasks[current] = { ...before };
      this._error = message;
    };

    let res: Response;
    try {
      res = await this.fetchImpl(`${this.baseURL}/api/tasks/${id}`, {
        method: 'PATCH',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(patch),
      });
    } catch (err) {
      rollback('failed to update task');
      throw err;
    }
    if (!res.ok) {
      rollback(`update failed (HTTP ${res.status})`);
      throw new Error(`PATCH task ${id}: HTTP ${res.status}`);
    }
    let updated: Task;
    try {
      updated = (await res.json()) as Task;
    } catch (err) {
      rollback('invalid server response');
      throw err;
    }
    const current = this._tasks.findIndex((t) => t.id === id);
    if (current !== -1) this._tasks[current] = { ...updated };
    this._error = null;
  }
}
