// @acme/retry v1.0.0: legacy immediate retry helper with no backoff.
export async function retry(attempts, fn) {
  let lastError;
  for (let i = 0; i < attempts; i += 1) {
    try {
      return await fn();
    } catch (err) {
      lastError = err;
    }
  }
  throw lastError;
}
