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

	mu     sync.Mutex
	cache  map[string]Record
	minGen map[string]int64 // highest generation observed for each id
}

func New(store Store) *Service {
	return &Service{
		store:  store,
		cache:  make(map[string]Record),
		minGen: make(map[string]int64),
	}
}

// cached returns a cache entry that is at least as new as the minimum
// generation this service has observed for the id.
func (s *Service) cached(id string) (Record, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	rec, ok := s.cache[id]
	if !ok || rec.Generation < s.minGen[id] {
		return Record{}, false
	}
	return rec, true
}

func (s *Service) isCurrent(rec Record) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	return rec.Generation >= s.minGen[rec.ID]
}

// Get serves a cached record when present; otherwise it fills from the replica,
// falling back to the primary whenever the replica is behind, missing, or
// failing. Cache locks are never held across store I/O.
func (s *Service) Get(ctx context.Context, id string) (Record, error) {
	if rec, ok := s.cached(id); ok {
		return rec, nil
	}

	for {
		rec, err := s.store.GetReplica(ctx, id)
		if err != nil || !s.isCurrent(rec) {
			if cached, ok := s.cached(id); ok {
				return cached, nil
			}
			rec, err = s.store.GetPrimary(ctx, id)
		}
		if err != nil {
			return Record{}, err
		}

		s.mu.Lock()
		required := s.minGen[id]
		if rec.Generation < required {
			// An update (or newer fill) raced with this read. Prefer an
			// already-cached fresh record; otherwise retry from primary.
			if existing, ok := s.cache[id]; ok && existing.Generation >= required {
				s.mu.Unlock()
				return existing, nil
			}
			s.mu.Unlock()
			continue
		}
		if existing, ok := s.cache[id]; ok && existing.Generation > rec.Generation {
			// A newer fill won the race; never move the cache backwards.
			s.mu.Unlock()
			return existing, nil
		}
		s.cache[id] = rec
		if rec.Generation > s.minGen[id] {
			s.minGen[id] = rec.Generation
		}
		s.mu.Unlock()
		return rec, nil
	}
}

// Update writes to the primary and invalidates the cached entry while recording
// the new minimum generation all subsequent reads must observe.
func (s *Service) Update(ctx context.Context, id, name string) (Record, error) {
	rec, err := s.store.Put(ctx, id, name)
	if err != nil {
		return Record{}, err
	}
	s.mu.Lock()
	if rec.Generation > s.minGen[id] {
		s.minGen[id] = rec.Generation
	}
	delete(s.cache, id)
	s.mu.Unlock()
	return rec, nil
}
