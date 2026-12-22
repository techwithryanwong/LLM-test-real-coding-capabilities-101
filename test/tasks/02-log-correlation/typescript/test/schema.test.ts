import test from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { diagnose } from '../src/diagnose.ts';

// Visible test: checks only the report contract, not the correctness of the
// causal analysis. Hidden grader tests validate the incident facts and lines.
test('report satisfies the output contract', () => {
  const logDir = fileURLToPath(new URL('../../logs', import.meta.url));
  const report = diagnose(logDir);
  assert.ok(report.incident_request_id.length > 0);
  assert.ok(report.root_cause.length > 0);
  assert.equal(report.terminal_status, 500);
  assert.ok(report.causal_chain.length >= 2);
  for (const [index, ev] of report.causal_chain.entries()) {
    assert.ok(ev.id && ev.ts && ev.service && ev.event, `incomplete chain event at ${index}`);
    if (index > 0) {
      assert.ok(report.causal_chain[index - 1].ts <= ev.ts, 'chain must be in timestamp order');
    }
  }
});
