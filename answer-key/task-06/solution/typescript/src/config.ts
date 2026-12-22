export interface Config {
  addr: string;
  dataFile: string;
  retryBaseMs: number;
}

const DEFAULT_ADDR = ':8080';
const DEFAULT_DATA_FILE = './data/notes.json';
const DEFAULT_RETRY_BASE_MS = 200;

function pick(primary: string | undefined, legacy: string | undefined, fallback: string): string {
  const first = (primary ?? '').trim();
  if (first !== '') return first;
  const second = (legacy ?? '').trim();
  if (second !== '') return second;
  return fallback;
}

function parsePositiveInt(raw: string): number {
  const trimmed = raw.trim();
  if (!/^\d+$/.test(trimmed)) {
    throw new Error(`invalid retry base ${JSON.stringify(raw)}: must be a positive integer`);
  }
  const parsed = Number(trimmed);
  if (!Number.isSafeInteger(parsed) || parsed <= 0) {
    throw new Error(`invalid retry base ${JSON.stringify(raw)}: must be a positive integer`);
  }
  return parsed;
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): Config {
  const addr = pick(env.NOTES_ADDR, env.ADDR, DEFAULT_ADDR);
  const dataFile = pick(env.NOTES_DATA_FILE, env.NOTES_FILE, DEFAULT_DATA_FILE);
  const rawBase = pick(env.NOTES_RETRY_BASE_MS, env.RETRY_BASE_MS, String(DEFAULT_RETRY_BASE_MS));
  return { addr, dataFile, retryBaseMs: parsePositiveInt(rawBase) };
}
