export interface Config {
  addr: string;
  dataFile: string;
  retryBaseMs: number;
}

const DEFAULT_ADDR = ':8080';
const DEFAULT_DATA_FILE = './data/notes.json';
const DEFAULT_RETRY_BASE_MS = 200;

export function loadConfig(env: NodeJS.ProcessEnv = process.env): Config {
  const addr = env.ADDR || DEFAULT_ADDR;
  const dataFile = env.NOTES_FILE || DEFAULT_DATA_FILE;
  let retryBaseMs = DEFAULT_RETRY_BASE_MS;
  const raw = env.RETRY_BASE_MS;
  if (raw !== undefined && raw !== '') {
    const parsed = Number(raw);
    if (!Number.isInteger(parsed) || parsed <= 0) {
      throw new Error(`invalid RETRY_BASE_MS ${JSON.stringify(raw)}: must be a positive integer`);
    }
    retryBaseMs = parsed;
  }
  return { addr, dataFile, retryBaseMs };
}
