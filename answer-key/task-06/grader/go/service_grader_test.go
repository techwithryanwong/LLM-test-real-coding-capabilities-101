package grader_test

import (
	"context"
	"errors"
	"testing"
	"time"

	"bench/task06/config"
	"bench/task06/notes"
)

type graderStore struct {
	failures int
	attempts int
	saved    []string
	onCall   func()
}

func (g *graderStore) Save(note string) error {
	g.attempts++
	if g.onCall != nil {
		g.onCall()
	}
	if g.attempts <= g.failures {
		return errors.New("transient")
	}
	g.saved = append(g.saved, note)
	return nil
}

func TestGraderRetryBackoffTimingAndSuccess(t *testing.T) {
	store := &graderStore{failures: 2}
	svc := notes.New(config.Config{RetryBaseMS: 15}, store)
	start := time.Now()
	err := svc.Save(context.Background(), "hello")
	elapsed := time.Since(start)
	if err != nil {
		t.Fatalf("Save: %v", err)
	}
	if store.attempts != 3 {
		t.Fatalf("attempts = %d, want 3", store.attempts)
	}
	if len(store.saved) != 1 || store.saved[0] != "hello" {
		t.Fatalf("saved = %v", store.saved)
	}
	// Expected waits: 15ms + 30ms = 45ms.
	if elapsed < 40*time.Millisecond {
		t.Fatalf("elapsed = %v, want at least ~45ms of exponential backoff", elapsed)
	}
	if elapsed > 2*time.Second {
		t.Fatalf("elapsed = %v, unexpectedly long", elapsed)
	}
}

func TestGraderRetryExhaustionReturnsLastError(t *testing.T) {
	store := &graderStore{failures: 99}
	svc := notes.New(config.Config{RetryBaseMS: 10}, store)
	start := time.Now()
	err := svc.Save(context.Background(), "never")
	elapsed := time.Since(start)
	if err == nil || err.Error() != "transient" {
		t.Fatalf("Save error = %v, want last store error 'transient'", err)
	}
	if store.attempts != 3 {
		t.Fatalf("attempts = %d, want 3 total attempts", store.attempts)
	}
	// Expected waits: 10ms + 20ms = 30ms.
	if elapsed < 25*time.Millisecond {
		t.Fatalf("elapsed = %v, want at least ~30ms of backoff", elapsed)
	}
	if len(store.saved) != 0 {
		t.Fatalf("saved should be empty, got %v", store.saved)
	}
}

func TestGraderRetryHonorsContextCancellationDuringBackoff(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	store := &graderStore{failures: 99, onCall: func() { cancel() }}
	svc := notes.New(config.Config{RetryBaseMS: 1500}, store)
	start := time.Now()
	err := svc.Save(ctx, "never")
	elapsed := time.Since(start)
	if !errors.Is(err, context.Canceled) {
		t.Fatalf("Save error = %v, want context.Canceled", err)
	}
	if elapsed > 400*time.Millisecond {
		t.Fatalf("cancellation took %v; should not wait for the 1.5s backoff", elapsed)
	}
	if store.attempts != 1 {
		t.Fatalf("attempts = %d, want 1", store.attempts)
	}
}
