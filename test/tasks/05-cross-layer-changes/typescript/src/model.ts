/** Shared task shapes for API, store, and view layers. */
export interface Task {
  id: number;
  title: string;
  notes: string;
  done: boolean;
  version: number;
}

export interface TaskPatch {
  title?: string;
  notes?: string;
  done?: boolean;
}
