import fs from 'node:fs';
import path from 'node:path';
import type { ChainEvent, LogLine, Report } from './types.ts';

export type { ChainEvent, Report } from './types.ts';

function readLogs(file: string): LogLine[] {
  return fs
    .readFileSync(file, 'utf8')
    .split('\n')
    .map((line) => line.trim())
    .filter((line) => line.length > 0)
    .map((line) => JSON.parse(line) as LogLine);
}

function toEvent(line: LogLine): ChainEvent {
  return { id: line.id, ts: line.ts, service: line.service, event: line.msg };
}

/**
 * Starter implementation: links only the web and app 500 lines for the failed
 * request. It does not follow the failed transaction into the database or
 * investigate which transaction held the lock.
 */
export function diagnose(logDir: string): Report {
  const all: LogLine[] = ['web', 'app', 'db'].flatMap((svc) => readLogs(path.join(logDir, `${svc}.jsonl`)));
  const webErr = all.find((line) => line.service === 'web' && line.status === 500 && line.request_id);
  if (!webErr) throw new Error('no failed web request found');
  const chain: ChainEvent[] = [toEvent(webErr)];
  for (const line of all) {
    if (line.service === 'app' && line.request_id === webErr.request_id && line.status === 500) {
      chain.push(toEvent(line));
    }
  }
  chain.sort((a, b) => a.ts.localeCompare(b.ts));
  return {
    incident_request_id: webErr.request_id ?? '',
    terminal_status: 500,
    blocking_transaction: '',
    failed_transaction: '',
    root_cause: 'The application returned HTTP 500 after the web tier forwarded the request.',
    causal_chain: chain,
  };
}
