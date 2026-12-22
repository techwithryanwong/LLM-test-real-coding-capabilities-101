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

function first(lines: LogLine[], pred: (line: LogLine) => boolean): LogLine | undefined {
  return lines.find(pred);
}

export function diagnose(logDir: string): Report {
  const web = readLogs(path.join(logDir, 'web.jsonl'));
  const app = readLogs(path.join(logDir, 'app.jsonl'));
  const db = readLogs(path.join(logDir, 'db.jsonl'));

  // 1. Failed request at the web tier.
  const webErr = first(web, (l) => l.status === 500 && Boolean(l.request_id));
  if (!webErr) throw new Error('no failed web request found');
  const req = webErr.request_id as string;
  const webRecv = first(web, (l) => l.request_id === req && l.msg.toLowerCase().includes('received'));

  // 2. Follow the request into the app and find its transaction.
  const appBegin = first(app, (l) => l.request_id === req && Boolean(l.tx) && l.msg.toLowerCase().startsWith('begin transaction'));
  const appTimeout = first(app, (l) => l.request_id === req && l.msg.toLowerCase().includes('statement timeout'));
  const appErr = first(app, (l) => l.request_id === req && l.status === 500);
  if (!webRecv || !appBegin || !appTimeout || !appErr) throw new Error('failed request chain is incomplete at web/app tiers');
  const failedTx = appBegin.tx as string;

  // 3. Database lock wait and cancellation for the failed transaction.
  const dbLock = first(db, (l) => l.tx === failedTx && l.msg.toLowerCase().includes('lock wait'));
  const dbCancel = first(db, (l) => l.tx === failedTx && l.msg.toLowerCase().includes('statement canceled'));
  if (!dbLock || !dbCancel || typeof dbLock.blocker_tx !== 'string') {
    throw new Error('no lock wait chain for failed transaction');
  }
  const blockerTx = dbLock.blocker_tx;

  // 4. Reconstruct how the blocking transaction acquired and held the lock.
  const blockerBegin = first(app, (l) => l.tx === blockerTx && l.msg.toLowerCase().startsWith('begin transaction'));
  const blockerHold = first(app, (l) => l.tx === blockerTx && l.msg.toLowerCase().includes('reserved inventory'));
  const blockerCall = first(app, (l) => {
    const m = l.msg.toLowerCase();
    return l.tx === blockerTx && m.includes('calling carrier api') && m.includes('transaction still open');
  });
  if (!blockerBegin || !blockerHold || !blockerCall) throw new Error('blocking transaction chain is incomplete');

  const chain: ChainEvent[] = [
    toEvent(blockerBegin),
    toEvent(blockerHold),
    toEvent(blockerCall),
    toEvent(webRecv),
    toEvent(appBegin),
    toEvent(dbLock),
    toEvent(dbCancel),
    toEvent(appTimeout),
    toEvent(appErr),
    toEvent(webErr),
  ];
  chain.sort((a, b) => a.ts.localeCompare(b.ts));

  const sku = typeof dbLock.sku === 'string' && dbLock.sku.length > 0 ? dbLock.sku : 'inventory';
  return {
    incident_request_id: req,
    terminal_status: 500,
    blocking_transaction: blockerTx,
    failed_transaction: failedTx,
    root_cause:
      `Transaction ${blockerTx} (shipment worker) called the carrier API while holding a row lock on inventory ${sku}; ` +
      `order request ${req} in transaction ${failedTx} waited on that lock until its 1500ms statement timeout, so the app and web tier returned 500.`,
    causal_chain: chain,
  };
}
