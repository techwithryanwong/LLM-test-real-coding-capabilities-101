// Package service implements a read-through cache over a primary and a
// lagging read replica.
package service

import (
	"context"
	"errors"
	"sync"
)

var ErrNotFound = errors.New("not found")

type Record struct {
	ID         string `json:"id"`
	Name       string `json:"name"`
	Generation int64  `json:"generation"`
}

type Store interface {
	GetPrimary(ctx context.Context, id string) (Record, error)
	GetReplica(ctx context.Context, id string) (Record, error)
	Put(ctx context.Context, id, name string) (Record, error)
}

type Service struct {
	store Store

	mu    sync.Mutex
	cache map[string]Record
}

func New(store Store) *Service {
	return &Service{store: store, cache: make(map[string]Record)}
}

// Get serves a cached record when present; otherwise it fills from the replica.
func (s *Service) Get(ctx context.Context, id string) (Record, error) {
	s.mu.Lock()
	if rec, ok := s.cache[id]; ok {
		s.mu.Unlock()
		return rec, nil
	}
	s.mu.Unlock()

	rec, err := s.store.GetReplica(ctx, id)
	if err != nil {
		return Record{}, err
	}
	s.mu.Lock()
	s.cache[id] = rec
	s.mu.Unlock()
	return rec, nil
}

// Update writes to the primary and invalidates the cached entry.
func (s *Service) Update(ctx context.Context, id, name string) (Record, error) {
	rec, err := s.store.Put(ctx, id, name)
	if err != nil {
		return Record{}, err
	}
	s.mu.Lock()
	delete(s.cache, id)
	s.mu.Unlock()
	return rec, nil
}
