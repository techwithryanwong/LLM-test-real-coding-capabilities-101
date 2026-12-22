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
    const idx = this._tasks.findIndex((t) => t.id === id);
    if (idx === -1) throw new Error(`task ${id} not found`);
    const before = { ...this._tasks[idx] };
    this._tasks[idx].done = !before.done;
    await this.patchWithRollback(idx, before, { done: this._tasks[idx].done });
  }

  /** New feature stub: optimistic edit with rollback and same-task ordering. */
  async edit(id: number, patch: TaskPatch): Promise<void> {
    void id;
    void patch;
    this._error = 'edit is not implemented yet';
    throw new Error('edit is not implemented yet');
  }

  private async patchWithRollback(idx: number, before: Task, patch: TaskPatch): Promise<void> {
    const id = before.id;
    let res: Response;
    try {
      res = await this.fetchImpl(`${this.baseURL}/api/tasks/${id}`, {
        method: 'PATCH',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(patch),
      });
      if (!res.ok) {
        this.rollback(idx, before, `update failed (HTTP ${res.status})`);
        throw new Error(`PATCH task ${id}: HTTP ${res.status}`);
      }
      const updated = (await res.json()) as Task;
      const current = this._tasks.findIndex((t) => t.id === id);
      if (current !== -1) this._tasks[current] = { ...updated };
      this._error = null;
    } catch (err) {
      if (!this._error) this.rollback(idx, before, 'failed to update task');
      throw err;
    }
  }

  private rollback(idx: number, before: Task, message: string): void {
    const current = this._tasks.findIndex((t) => t.id === before.id);
    if (current !== -1) this._tasks[current] = { ...before };
    else if (idx >= 0 && idx < this._tasks.length) this._tasks[idx] = { ...before };
    this._error = message;
  }
}
