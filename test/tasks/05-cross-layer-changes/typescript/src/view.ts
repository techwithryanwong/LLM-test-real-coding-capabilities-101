import type { Task } from './model.ts';

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/**
 * Renders the task board HTML. Starter UI renders titles/toggles/errors but
 * does not yet render notes.
 */
export function renderTasks(tasks: Task[], error: string | null = null): string {
  let html = '<div data-task-board="true">';
  if (error) {
    html += `<div role="alert" data-store-error="true">${escapeHtml(error)}</div>`;
  }
  if (tasks.length === 0) {
    html += '<p data-empty-state="true">No tasks yet.</p>';
  } else {
    html += '<ul>';
    for (const task of tasks) {
      html += `<li data-task-id="${task.id}">`;
      html += `<input type="checkbox" data-task-toggle="${task.id}"${task.done ? ' checked' : ''}>`;
      html += `<span data-task-title="${task.id}">${escapeHtml(task.title)}</span>`;
      html += '</li>';
    }
    html += '</ul>';
  }
  return `${html}</div>`;
}
