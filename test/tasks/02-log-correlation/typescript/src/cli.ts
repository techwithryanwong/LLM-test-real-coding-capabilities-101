import { diagnose } from './diagnose.ts';

const logDir = process.argv[2] ?? '../logs';
try {
  const report = diagnose(logDir);
  process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
} catch (err) {
  console.error('diagnose:', err instanceof Error ? err.message : err);
  process.exitCode = 1;
}
