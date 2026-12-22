// Package notes implements note saving with retry/backoff.
package notes

import (
	"context"
	"errors"
	"time"

	"bench/task06/config"
	"example.com/acme/retry"
)

// Store is the persistence target used by Service.
type Store interface {
	Save(note string) error
}

// Service retries failed saves using the vendored retry library.
type Service struct {
	cfg   config.Config
	store Store
}

func New(cfg config.Config, store Store) *Service {
	return &Service{cfg: cfg, store: store}
}

// Save attempts to persist the note up to 3 total attempts with exponential
// backoff starting at RetryBaseMS.
func (s *Service) Save(ctx context.Context, note string) error {
	if s.store == nil {
		return errors.New("notes: nil store")
	}
	base := time.Duration(s.cfg.RetryBaseMS) * time.Millisecond
	return retry.Do(ctx, retry.Config{MaxAttempts: 3, BaseDelay: base}, func(context.Context) error {
		return s.store.Save(note)
	})
}
