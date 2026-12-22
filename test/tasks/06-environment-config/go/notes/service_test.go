package notes_test

import (
	"context"
	"errors"
	"testing"

	"bench/task06/config"
	"bench/task06/notes"
)

type flakyStore struct {
	failures int
	attempts int
	saved    []string
}

func (f *flakyStore) Save(note string) error {
	f.attempts++
	if f.attempts <= f.failures {
		return errors.New("transient store error")
	}
	f.saved = append(f.saved, note)
	return nil
}

func TestSaveRetriesTransientFailures(t *testing.T) {
	store := &flakyStore{failures: 2}
	svc := notes.New(config.Config{Addr: ":0", RetryBaseMS: 1}, store)
	if err := svc.Save(context.Background(), "buy milk"); err != nil {
		t.Fatalf("Save: %v", err)
	}
	if store.attempts != 3 {
		t.Fatalf("attempts = %d, want 3", store.attempts)
	}
	if len(store.saved) != 1 || store.saved[0] != "buy milk" {
		t.Fatalf("saved = %v", store.saved)
	}
}

func TestSaveGivesUpAfterThreeAttempts(t *testing.T) {
	store := &flakyStore{failures: 10}
	svc := notes.New(config.Config{Addr: ":0", RetryBaseMS: 1}, store)
	if err := svc.Save(context.Background(), "never"); err == nil {
		t.Fatalf("Save should fail after 3 attempts")
	}
	if store.attempts != 3 {
		t.Fatalf("attempts = %d, want 3", store.attempts)
	}
}
