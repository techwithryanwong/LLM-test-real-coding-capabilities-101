import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { diagnose } from '../src/diagnose.ts';

interface Ref { id: string; ts: string; service: string; }

function loadRefs(logDir: string): Map<string, Ref> {
  const refs = new Map<string, Ref>();
  for (const svc of ['web', 'app', 'db']) {
    for (const line of fs.readFileSync(path.join(logDir, `${svc}.jsonl`), 'utf8').split('\n')) {
      if (!line.trim()) continue;
      const r = JSON.parse(line) as Ref;
      refs.set(r.id, r);
    }
  }
  return refs;
}

test('grader: incident report matches causal timeline', () => {
  const logDir = fileURLToPath(new URL('../../logs', import.meta.url));
  const report = diagnose(logDir);
  assert.equal(report.incident_request_id, 'req-7f3a9c');
  assert.equal(report.terminal_status, 500);
  assert.equal(report.blocking_transaction, 'tx-55aa');
  assert.equal(report.failed_transaction, 'tx-91c2');

  const refs = loadRefs(logDir);
  const required = [
    'app-0013', 'app-0015', 'web-0015', 'app-0018', 'db-0013',
    'db-0014', 'app-0020', 'app-0021', 'web-0016',
  ];
  const allowed = new Set([
    ...required, 'app-0014', 'db-0011',
    'app-0012', 'app-0016', 'app-0017', 'app-0019', 'db-0012',
  ]);
  const got = new Set<string>();
  for (const [i, ev] of report.causal_chain.entries()) {
    assert.ok(!got.has(ev.id), `duplicate chain line ${ev.id}`);
    got.add(ev.id);
    const ref = refs.get(ev.id);
    assert.ok(ref, `unknown log id ${ev.id}`);
    assert.equal(ev.ts, ref.ts, `timestamp mismatch for ${ev.id}`);
    assert.equal(ev.service, ref.service, `service mismatch for ${ev.id}`);
    assert.ok(ev.event.length > 0, `empty event text for ${ev.id}`);
    assert.ok(allowed.has(ev.id), `line ${ev.id} is noise or aftermath`);
    if (i > 0) assert.ok(report.causal_chain[i - 1].ts <= ev.ts, `chain not chronological at ${ev.id}`);
  }
  for (const id of required) assert.ok(got.has(id), `missing required causal line ${id}`);
  assert.ok(got.has('app-0014') || got.has('db-0011'), 'missing lock acquisition/held evidence');
  assert.ok(report.causal_chain.length >= 10 && report.causal_chain.length <= 12, `chain length ${report.causal_chain.length} not 10..12`);

  const rc = report.root_cause.toLowerCase();
  assert.ok(rc.includes('carrier'), 'root_cause should mention carrier API call');
  assert.ok(rc.includes('transaction') || rc.includes('tx-55aa'), 'root_cause should mention blocking transaction');
  assert.ok(rc.includes('lock') || rc.includes('inventory'), 'root_cause should mention lock/inventory');
  assert.ok(rc.includes('timeout') || rc.includes('timed out'), 'root_cause should mention timeout');
});
