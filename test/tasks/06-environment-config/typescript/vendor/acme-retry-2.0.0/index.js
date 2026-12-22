// @acme/retry v2.0.0: configurable exponential backoff retry with AbortSignal.
function abortError(signal) {
  if (signal && signal.reason !== undefined) return signal.reason;
  const err = new Error('The operation was aborted');
  err.name = 'AbortError';
  return err;
}

function sleep(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(abortError(signal));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(abortError(signal));
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

/**
 * Call fn up to config.maxAttempts total attempts. After a failed attempt
 * (except the last) wait config.baseDelayMs * 2^(attempt-1).
 */
export async function retry(config, fn) {
  const maxAttempts = Math.max(1, config?.maxAttempts ?? 3);
  const baseDelayMs = Math.max(0, config?.baseDelayMs ?? 0);
  const signal = config?.signal;
  let lastError;
  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    if (signal?.aborted) throw abortError(signal);
    try {
      return await fn();
    } catch (err) {
      lastError = err;
    }
    if (attempt < maxAttempts) {
      await sleep(baseDelayMs * 2 ** (attempt - 1), signal);
    }
  }
  throw lastError;
}
