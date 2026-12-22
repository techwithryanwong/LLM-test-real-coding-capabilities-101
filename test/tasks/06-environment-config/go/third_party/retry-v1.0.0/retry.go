// Package retry v1.0.0: legacy immediate retry helper with no backoff.
package retry

// Do calls fn up to attempts times, returning the last error.
func Do(attempts int, fn func() error) error {
	if attempts < 1 {
		attempts = 1
	}
	var last error
	for i := 0; i < attempts; i++ {
		if err := fn(); err == nil {
			return nil
		} else {
			last = err
		}
	}
	return last
}
