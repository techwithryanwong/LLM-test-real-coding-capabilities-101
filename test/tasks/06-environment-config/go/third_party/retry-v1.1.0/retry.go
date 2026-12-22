// Package retry v1.1.0: context-aware exponential backoff retry helper.
package retry

import (
	"context"
	"time"
)

// Config controls retry behavior.
type Config struct {
	MaxAttempts int
	BaseDelay   time.Duration
}

// Do calls fn up to MaxAttempts times. After a failed attempt (except the last)
// it waits BaseDelay * 2^(attempt-1), returning early if ctx is cancelled.
func Do(ctx context.Context, cfg Config, fn func(context.Context) error) error {
	attempts := cfg.MaxAttempts
	if attempts < 1 {
		attempts = 1
	}
	var last error
	for attempt := 1; attempt <= attempts; attempt++ {
		if err := ctx.Err(); err != nil {
			return err
		}
		if err := fn(ctx); err == nil {
			return nil
		} else {
			last = err
		}
		if attempt == attempts {
			break
		}
		delay := cfg.BaseDelay << (attempt - 1)
		if delay < 0 {
			delay = 0
		}
		timer := time.NewTimer(delay)
		select {
		case <-ctx.Done():
			timer.Stop()
			return ctx.Err()
		case <-timer.C:
		}
	}
	return last
}
